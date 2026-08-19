"""Offline replay test for the tail-flush fix.

Simulates a live session: feeds a real meeting WAV in 200ms chunks, then keeps
feeding pure silence (what a mic sends after the speaker stops). Verifies that
the last utterance is emitted DURING feed() — not only at end_session().

Run:  cd backend && python test_tail_flush.py <audio.wav>
"""
import asyncio
import struct
import sys
import wave

from app.services.asr_client import FunasrCpuClient


async def main(path: str) -> None:
    with wave.open(path, "rb") as wf:
        assert wf.getframerate() == 16000 and wf.getnchannels() == 1
        pcm = wf.readframes(wf.getnframes())

    samples = struct.unpack(f"<{len(pcm)//2}h", pcm)
    dur = len(samples) / 16000
    print(f"loaded {path}: {dur:.1f}s")

    client = FunasrCpuClient()
    sid = await client.start_session()

    chunk = 3200  # 200ms
    emitted_during_feed = 0

    # Phase 1: replay the real audio.
    for i in range(0, len(samples), chunk):
        block = struct.pack(f"<{len(samples[i:i+chunk])}h", *samples[i:i+chunk])
        async for res in client.feed(sid, block):
            emitted_during_feed += 1
            print(f"  [feed]      ts={res.start_ts:7.2f}-{res.end_ts:7.2f}  {res.text[:40]!r}")

    # Phase 2: speaker has stopped — mic keeps sending silence frames.
    silence = struct.pack("<3200h", *([0] * 3200))  # 200ms of zeros
    for _ in range(15):  # 3s of trailing silence
        async for res in client.feed(sid, silence):
            emitted_during_feed += 1
            print(f"  [feed+sil]  ts={res.start_ts:7.2f}-{res.end_ts:7.2f}  {res.text[:40]!r}")

    emitted_at_end = 0
    async for res in client.end_session(sid):
        emitted_at_end += 1
        print(f"  [end]       ts={res.start_ts:7.2f}-{res.end_ts:7.2f}  {res.text[:40]!r}")

    print(f"\nresult: {emitted_during_feed} emitted live, {emitted_at_end} left for end_session")
    if emitted_at_end == 0:
        print("✓ PASS — nothing was stuck in the buffer; the last sentence flushed live")
    else:
        print("✗ FAIL — utterances still stuck until Stop")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "audio/meeting-3.wav"))
