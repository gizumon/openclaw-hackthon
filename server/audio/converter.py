"""
Audio format conversion utilities.

Twilio Media Streams: mulaw 8kHz
Gemini STT input:     PCM16 16kHz  (audio/pcm;rate=16000)
Gemini TTS output:    PCM16 24kHz  (⚠️ verify actual rate)

Reference: https://www.twilio.com/docs/voice/media-streams
"""
import audioop
import io
import wave

TWILIO_RATE = 8000
GEMINI_STT_RATE = 16000
GEMINI_TTS_RATE = 24000  # ⚠️ Verify actual Gemini TTS output sample rate


def mulaw_to_pcm16_8k(mulaw_bytes: bytes) -> bytes:
    """mulaw → PCM16 (same 8kHz sample rate)"""
    return audioop.ulaw2lin(mulaw_bytes, 2)


def resample_pcm16(pcm_bytes: bytes, src_rate: int, dst_rate: int) -> bytes:
    """Resample PCM16 mono audio"""
    result, _ = audioop.ratecv(pcm_bytes, 2, 1, src_rate, dst_rate, None)
    return result


def mulaw_to_gemini_pcm(mulaw_bytes: bytes) -> bytes:
    """mulaw 8kHz → PCM16 16kHz (Gemini STT format)"""
    pcm_8k = mulaw_to_pcm16_8k(mulaw_bytes)
    return resample_pcm16(pcm_8k, TWILIO_RATE, GEMINI_STT_RATE)


def gemini_tts_to_mulaw(pcm_bytes: bytes) -> bytes:
    """PCM16 24kHz (Gemini TTS output) → mulaw 8kHz (Twilio format)"""
    pcm_8k = resample_pcm16(pcm_bytes, GEMINI_TTS_RATE, TWILIO_RATE)
    return audioop.lin2ulaw(pcm_8k, 2)


def pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = GEMINI_STT_RATE) -> bytes:
    """Wrap raw PCM16 bytes in a WAV container"""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def compute_rms(mulaw_bytes: bytes) -> int:
    """Compute RMS energy of mulaw audio (used for silence detection)"""
    pcm = audioop.ulaw2lin(mulaw_bytes, 2)
    return audioop.rms(pcm, 2)
