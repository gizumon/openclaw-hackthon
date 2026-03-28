"""
音声会話パイプラインの結合テスト（Twilio 不使用）

テスト順:
  1. Audio Converter  - mulaw ↔ PCM16 変換
  2. Gemini TTS       - テキスト → mulaw 音声
  3. Gemini LLM       - テキスト → 返答テキスト（ストリーミング）
  4. Gemini STT       - 音声 → テキスト（macOS say で生成した音声を使用）
  5. Full Pipeline    - STT → LLM → TTS の連結
"""
import asyncio
import subprocess
import sys
import tempfile
import wave

# プロジェクトルートを path に追加
sys.path.insert(0, ".")


# ── 1. Audio Converter ────────────────────────────────────────────────────────

def test_audio_converter():
    print("── 1. Audio Converter ──")
    import audioop
    from server.audio.converter import (
        gemini_tts_to_mulaw,
        mulaw_to_gemini_pcm,
        pcm16_to_wav,
    )

    # ダミー mulaw 160 bytes (20ms @ 8kHz)
    silence_pcm = b"\x00" * 320
    mulaw_chunk = audioop.lin2ulaw(silence_pcm, 2)

    pcm16 = mulaw_to_gemini_pcm(mulaw_chunk)
    assert len(pcm16) > 0, "mulaw_to_gemini_pcm returned empty"

    wav = pcm16_to_wav(pcm16)
    assert wav[:4] == b"RIFF", "pcm16_to_wav: invalid WAV header"

    dummy_tts_pcm = b"\x00" * 960  # 20ms @ 24kHz (PCM16)
    mulaw_out = gemini_tts_to_mulaw(dummy_tts_pcm)
    assert len(mulaw_out) > 0, "gemini_tts_to_mulaw returned empty"

    print(f"  mulaw({len(mulaw_chunk)}B) → PCM16({len(pcm16)}B) → WAV({len(wav)}B)")
    print(f"  TTS PCM16({len(dummy_tts_pcm)}B) → mulaw({len(mulaw_out)}B)")
    print("  ✓ PASS\n")


# ── 2. Gemini TTS ─────────────────────────────────────────────────────────────

async def test_tts():
    print("── 2. Gemini TTS ──")
    from server.tts.gemini_tts import synthesize_speech

    text = "こんにちは。タクシー配車センターです。どのようなご用件でしょうか。"
    audio = await synthesize_speech(text)

    if not audio:
        print("  ✗ FAIL: returned empty bytes")
        return None

    print(f"  入力テキスト: {text!r}")
    print(f"  出力音声: {len(audio)} bytes (mulaw 8kHz)")

    # WAV として保存して確認
    out_path = "output/tts_output.wav"
    _mulaw_to_wav_file(audio, out_path)
    print(f"  保存先: {out_path}  (afplay {out_path} で再生可能)")
    print("  ✓ PASS\n")
    return audio


# ── 3. Gemini LLM ─────────────────────────────────────────────────────────────

async def test_llm():
    print("── 3. Gemini LLM ──")
    from server.llm.factory import generate_response
    from server.models.conversation import Role, add_message, create_session

    session = create_session(
        call_sid="test-call",
        stream_sid="test-stream",
        system_prompt=(
            "あなたはタクシー配車オペレーターです。"
            "簡潔に日本語で1〜2文で返答してください。"
        ),
    )
    session = add_message(
        session, Role.USER, "網走駅前から2名でタクシーを呼びたいです。"
    )

    print("  ユーザー: 網走駅前から2名でタクシーを呼びたいです。")
    print("  アシスタント: ", end="", flush=True)

    full = ""
    async for sentence in generate_response(session):
        print(sentence, end=" ", flush=True)
        full += sentence

    print()
    if not full:
        print("  ✗ FAIL: empty response")
        return None

    print(f"  合計: {len(full)} 文字")
    print("  ✓ PASS\n")
    return full


# ── 4. Gemini STT ─────────────────────────────────────────────────────────────

async def test_stt():
    print("── 4. Gemini STT ──")
    import audioop
    from server.stt.gemini_stt import transcribe_audio

    test_text = "網走駅まで2名でお願いします"
    print(f"  テスト音声テキスト: {test_text!r}")

    # macOS say → AIFF → WAV(PCM16 8kHz) → mulaw
    mulaw_chunks = _generate_test_audio(test_text)
    if not mulaw_chunks:
        print("  ✗ FAIL: 音声生成に失敗")
        return None

    transcript = await transcribe_audio(mulaw_chunks)

    print(f"  STT 結果: {transcript!r}")
    if not transcript:
        print("  ✗ FAIL: 空の文字起こし結果")
        return None

    print("  ✓ PASS\n")
    return transcript


# ── 5. Full Pipeline: STT → LLM → TTS ────────────────────────────────────────

async def test_full_pipeline():
    print("── 5. Full Pipeline (STT → LLM → TTS) ──")
    from server.llm.factory import generate_response
    from server.models.conversation import Role, add_message, create_session
    from server.stt.gemini_stt import transcribe_audio
    from server.tts.gemini_tts import synthesize_speech

    # 1) STT
    mulaw_chunks = _generate_test_audio("タクシーをお願いします。網走駅前です。")
    transcript = await transcribe_audio(mulaw_chunks) if mulaw_chunks else ""
    print(f"  [STT] → {transcript!r}")

    if not transcript:
        print("  ✗ FAIL: STT returned empty\n")
        return

    # 2) LLM
    session = create_session(
        "test-call", "test-stream",
        "あなたはタクシー配車オペレーターです。簡潔に日本語で返答してください。",
    )
    session = add_message(session, Role.USER, transcript)

    response_text = ""
    tts_audios: list[bytes] = []

    async for sentence in generate_response(session):
        print(f"  [LLM] → {sentence!r}")
        response_text += sentence

        # 3) TTS (sentence-level)
        audio = await synthesize_speech(sentence)
        if audio:
            tts_audios.append(audio)

    total_audio = b"".join(tts_audios)
    print(f"  [TTS] → {len(total_audio)} bytes total mulaw audio")

    if total_audio:
        out = "output/pipeline_output.wav"
        _mulaw_to_wav_file(total_audio, out)
        print(f"  保存先: {out}  (afplay {out} で再生可能)")
        print("  ✓ PASS\n")
    else:
        print("  ✗ FAIL: TTS returned no audio\n")


# ── Utilities ─────────────────────────────────────────────────────────────────

def _generate_test_audio(text: str) -> list[bytes]:
    """macOS say → AIFF → WAV PCM16 8kHz → mulaw chunks"""
    import audioop

    try:
        with tempfile.NamedTemporaryFile(suffix=".aiff", delete=False) as f:
            aiff_path = f.name
        wav_path = aiff_path.replace(".aiff", ".wav")

        subprocess.run(["say", "-o", aiff_path, text], check=True, capture_output=True)
        subprocess.run(
            ["afconvert", "-f", "WAVE", "-d", "LEI16@8000", aiff_path, wav_path],
            check=True, capture_output=True,
        )

        with wave.open(wav_path, "rb") as wf:
            pcm_bytes = wf.readframes(wf.getnframes())

        mulaw_bytes = audioop.lin2ulaw(pcm_bytes, 2)

        chunk_size = 160  # 20ms @ 8kHz
        return [mulaw_bytes[i : i + chunk_size] for i in range(0, len(mulaw_bytes), chunk_size)]

    except Exception as e:
        print(f"  音声生成エラー: {e}")
        return []


def _mulaw_to_wav_file(mulaw_bytes: bytes, path: str) -> None:
    import audioop

    pcm = audioop.ulaw2lin(mulaw_bytes, 2)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(8000)
        wf.writeframes(pcm)


# ── Main ──────────────────────────────────────────────────────────────────────

async def main():
    print("=" * 50)
    print("  OpenClaw Voice Pipeline Test")
    print("=" * 50 + "\n")

    results = {}

    try:
        test_audio_converter()
        results["converter"] = "✓"
    except Exception as e:
        print(f"  ✗ FAIL: {e}\n")
        results["converter"] = "✗"

    try:
        r = await test_tts()
        results["tts"] = "✓" if r else "✗"
    except Exception as e:
        print(f"  ✗ FAIL: {e}\n")
        results["tts"] = "✗"

    try:
        r = await test_llm()
        results["llm"] = "✓" if r else "✗"
    except Exception as e:
        print(f"  ✗ FAIL: {e}\n")
        results["llm"] = "✗"

    try:
        r = await test_stt()
        results["stt"] = "✓" if r else "✗"
    except Exception as e:
        print(f"  ✗ FAIL: {e}\n")
        results["stt"] = "✗"

    try:
        await test_full_pipeline()
        results["pipeline"] = "✓"
    except Exception as e:
        print(f"  ✗ FAIL: {e}\n")
        results["pipeline"] = "✗"

    print("=" * 50)
    print("  結果サマリー")
    print("=" * 50)
    for name, status in results.items():
        print(f"  {status}  {name}")
    print()


if __name__ == "__main__":
    asyncio.run(main())
