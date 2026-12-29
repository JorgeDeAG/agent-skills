"""
tts_cache.py - Shared voice-over cache for every explainer video on this PC.

Each sentence is synthesised once and stored as a WAV, keyed by a hash of
(engine, voice, settings, final text). Re-rendering a video, or reusing a sentence in another
video, reads the WAV from disk: same voice, same timing, and for cloud voices nothing is sent again.

Locations (override the root with the EXPLAINER_VIDEO_HOME environment variable):
    ~/.cache/explainer-video/voices/     Piper voice models (<voice>.onnx + .onnx.json)
    ~/.cache/explainer-video/tts_cache/  cached sentences + index.jsonl

    from tts_cache import synth
    audio, sr = synth("Hello.", engine="piper", voice="en_US-ryan-high", length_scale=1.02)
    audio, sr = synth("Здравейте.", engine="edge", voice="bg-BG-BorislavNeural")
    audio, sr = synth("Hola.", engine="clone", voice="voz-clonada")  # the user's cloned voice, local, slow
"""
import hashlib
import json
import os
import subprocess
import wave

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # numpy fails to start on a PC short of memory otherwise
import numpy as np  # noqa: E402

HOME = os.environ.get("EXPLAINER_VIDEO_HOME") or os.path.join(os.path.expanduser("~"), ".cache", "explainer-video")
CACHE_DIR = os.path.join(HOME, "tts_cache")
VOICES_DIR = os.path.join(HOME, "voices")

_piper_voices = {}


def _key(engine, voice, settings, text):
    blob = json.dumps([engine, voice, settings, text], ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:16]


def _read_wav(path):
    with wave.open(path, "rb") as wf:
        sr = wf.getframerate()
        pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
    return pcm.astype(np.float32) / 32768.0, sr


def _write_wav(path, pcm16, sr):
    tmp = path + ".tmp"
    with wave.open(tmp, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm16.tobytes())
    os.replace(tmp, path)


def voice_path(voice):
    return os.path.join(VOICES_DIR, voice + ".onnx")


def _piper(text, voice, settings):
    from piper import PiperVoice, SynthesisConfig
    if voice not in _piper_voices:
        path = voice_path(voice)
        if not os.path.exists(path) or not os.path.exists(path + ".json"):
            raise SystemExit(f"Piper voice '{voice}' is not installed in {VOICES_DIR}.\n"
                             f"Download it with scripts/get_voice.ps1 (Windows) or scripts/get_voice.py.")
        _piper_voices[voice] = PiperVoice.load(path)
    v = _piper_voices[voice]
    cfg = SynthesisConfig(**settings)
    pcm = np.concatenate([np.frombuffer(ch.audio_int16_bytes, dtype=np.int16)
                          for ch in v.synthesize(text, syn_config=cfg)])
    return pcm, v.config.sample_rate


def _edge(text, voice, settings, sr=24000):
    """Microsoft Edge neural voices (cloud): the text is sent to Microsoft once, on a cache miss."""
    import asyncio
    import ssl
    import tempfile
    import edge_tts
    import edge_tts.communicate
    import imageio_ffmpeg
    # edge_tts pins certifi, which misses this machine's egress CA (SSL_CERT_FILE) and the
    # TLS handshake to Microsoft fails verification; use the system bundle when one is set.
    cafile = os.environ.get("SSL_CERT_FILE")
    if cafile and os.path.isfile(cafile):
        edge_tts.communicate._SSL_CTX = ssl.create_default_context(cafile=cafile)
    # The websocket does not read the proxy environment by itself; on a machine behind an
    # egress proxy the direct connection is answered in plain HTTP and TLS fails.
    if "proxy" not in settings:
        proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
        if proxy:
            settings = {**settings, "proxy": proxy}
    with tempfile.TemporaryDirectory() as tmp:
        mp3 = os.path.join(tmp, "a.mp3")
        asyncio.run(edge_tts.Communicate(text, voice, **settings).save(mp3))
        raw = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-i", mp3,
                              "-f", "s16le", "-ac", "1", "-ar", str(sr), "-"],
                             check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype=np.int16), sr


_clone_worker = None


def _clone_reply():
    while True:
        line = _clone_worker.stdout.readline()
        if not line:
            return {}
        try:
            return json.loads(line)
        except ValueError:
            continue


def _clone(text, voice, settings):
    """the user's cloned voice (Qwen3-TTS, local): a persistent worker in its own venv
    (scripts/clone_worker.py), because torch does not belong in this venv and the
    model must load once per build, not once per sentence. Minutes per sentence on CPU;
    the cache above means each sentence is generated only once. Nothing leaves the machine."""
    global _clone_worker
    import tempfile
    if _clone_worker is None or _clone_worker.poll() is not None:
        py = os.path.join(HOME, "qwen-venv", "bin", "python")
        worker = os.path.join(os.path.dirname(os.path.abspath(__file__)), "clone_worker.py")
        if not os.path.isfile(py):
            raise SystemExit(
                f"the user's cloned voice needs its venv at {py} (torch CPU + qwen-tts).\n"
                "Create it: python3 -m venv ~/.cache/explainer-video/qwen-venv && "
                "~/.cache/explainer-video/qwen-venv/bin/pip install torch "
                "--index-url https://download.pytorch.org/whl/cpu && "
                "~/.cache/explainer-video/qwen-venv/bin/pip install qwen-tts")
        _clone_worker = subprocess.Popen(
            [py, worker], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        ready = _clone_reply()
        if not ready.get("ready"):
            err = ready.get("error", "worker did not start")
            _clone_worker.kill()
            _clone_worker = None
            raise SystemExit(f"the user's cloned voice worker failed: {err}")
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "frase.wav")
        _clone_worker.stdin.write(json.dumps({"text": text, "out": out}, ensure_ascii=False) + "\n")
        _clone_worker.stdin.flush()
        reply = _clone_reply()
        if not reply.get("ok"):
            raise SystemExit(f"the user's cloned voice failed on {text[:60]!r}: {reply.get('error')}")
        audio, sr = _read_wav(out)
    return (audio * 32768.0).astype(np.int16), sr


ENGINES = {"piper": _piper, "edge": _edge, "clone": _user}


def synth(text, engine="piper", voice="en_US-ryan-high", **settings):
    """Return (audio float32, sample_rate) for text, from the cache when possible."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    k = _key(engine, voice, settings, text)
    path = os.path.join(CACHE_DIR, f"{engine}_{voice}_{k}.wav")
    if os.path.exists(path):
        return _read_wav(path)
    pcm, sr = ENGINES[engine](text, voice, settings)
    _write_wav(path, pcm, sr)
    with open(os.path.join(CACHE_DIR, "index.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps({"file": os.path.basename(path), "engine": engine, "voice": voice,
                            "settings": settings, "text": text}, ensure_ascii=False) + "\n")
    print(f"    synthesised [{engine}] {text[:60]}")
    return pcm.astype(np.float32) / 32768.0, sr
