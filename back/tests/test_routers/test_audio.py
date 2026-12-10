"""Test suite for the audio endpoints."""

from io import BytesIO
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from whombat import api, schemas

SAMPLERATE = 48_000
DURATION = 4.0


def tone_amplitude(samples: np.ndarray, samplerate: float, freq: float):
    """Amplitude of a pure tone at ``freq`` in a mono signal."""
    window = np.hanning(len(samples))
    spectrum = np.fft.rfft(samples * window)
    freqs = np.fft.rfftfreq(len(samples), 1 / samplerate)
    return 2 * np.abs(spectrum[np.argmin(np.abs(freqs - freq))]) / window.sum()


@pytest.fixture
async def two_tone_recording(
    session: AsyncSession,
    audio_dir: Path,
) -> schemas.Recording:
    """3 kHz tone throughout; 10 kHz tone between 1 s and 2.5 s."""
    time = np.arange(int(SAMPLERATE * DURATION)) / SAMPLERATE
    wave = 0.4 * np.sin(2 * np.pi * 3_000 * time)
    wave += (
        0.4 * np.sin(2 * np.pi * 10_000 * time) * ((time >= 1) & (time < 2.5))
    )
    path = audio_dir / "two_tones.wav"
    sf.write(path, wave, SAMPLERATE, subtype="FLOAT")
    recording = await api.recordings.create(
        session,
        path=path,
        audio_dir=audio_dir,
    )
    await session.commit()
    return recording


async def test_box_audio_contains_only_sound_inside_the_box(
    client: TestClient,
    cookies: dict[str, str],
    two_tone_recording: schemas.Recording,
):
    response = client.get(
        "/api/v1/audio/box/",
        params={
            "recording_uuid": str(two_tone_recording.uuid),
            "start_time": 1.0,
            "end_time": 2.5,
            "low_freq": 8_000,
            "high_freq": 12_000,
        },
        cookies=cookies,
    )

    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/wav"

    samples, samplerate = sf.read(BytesIO(response.content))
    assert samplerate == SAMPLERATE
    assert len(samples) / samplerate == pytest.approx(1.5, abs=1e-3)
    assert tone_amplitude(samples, samplerate, 10_000) == pytest.approx(
        0.4, rel=0.01
    )
    assert tone_amplitude(samples, samplerate, 3_000) < 1e-3


async def test_box_audio_speed_changes_playback_samplerate(
    client: TestClient,
    cookies: dict[str, str],
    two_tone_recording: schemas.Recording,
):
    response = client.get(
        "/api/v1/audio/box/",
        params={
            "recording_uuid": str(two_tone_recording.uuid),
            "start_time": 1.0,
            "end_time": 2.5,
            "low_freq": 8_000,
            "high_freq": 12_000,
            "speed": 0.5,
            "window_size": 0.01,
            "overlap": 0.75,
        },
        cookies=cookies,
    )

    assert response.status_code == 200
    samples, samplerate = sf.read(BytesIO(response.content))
    assert samplerate == SAMPLERATE // 2
    # Same samples, played back at half the rate.
    assert len(samples) == pytest.approx(1.5 * SAMPLERATE, abs=2)


async def test_box_audio_rejects_inverted_box(
    client: TestClient,
    cookies: dict[str, str],
    two_tone_recording: schemas.Recording,
):
    response = client.get(
        "/api/v1/audio/box/",
        params={
            "recording_uuid": str(two_tone_recording.uuid),
            "start_time": 2.0,
            "end_time": 1.0,
            "low_freq": 8_000,
            "high_freq": 12_000,
        },
        cookies=cookies,
    )

    assert response.status_code == 422
