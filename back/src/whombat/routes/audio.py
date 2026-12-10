"""REST API routes for audio."""

from io import BytesIO
from typing import Annotated
from uuid import UUID

import soundfile as sf
from fastapi import APIRouter, Depends, Header, HTTPException, Response
from fastapi.responses import StreamingResponse

from whombat import api, schemas
from whombat.routes.dependencies import Session, WhombatSettings

__all__ = ["audio_router"]

audio_router = APIRouter()

CHUNK_SIZE = 1024 * 256


@audio_router.get("/stream/")
async def stream_recording_audio(
    session: Session,
    settings: WhombatSettings,
    recording_uuid: UUID,
    start_time: float | None = None,
    end_time: float | None = None,
    speed: float = 1,
    range: str = Header(None),
) -> Response:
    """Stream the audio of a recording.

    Parameters
    ----------
    session
        Database session.
    settings
        Whombat settings.
    recording_uuid
        The ID of the recording.

    Returns
    -------
    Response
        The audio file.
    """
    audio_dir = settings.audio_dir
    recording = await api.recordings.get(
        session,
        recording_uuid,
    )

    start, _ = range.replace("bytes=", "").split("-")
    start = int(start)

    if start_time is not None:
        start_time = start_time * recording.time_expansion

    if end_time is not None:
        end_time = end_time * recording.time_expansion

    data, start, end, filesize = api.load_clip_bytes(
        path=audio_dir / recording.path,
        start=start,
        frames=CHUNK_SIZE,
        speed=speed * recording.time_expansion,
        start_time=start_time,
        end_time=end_time,
    )

    headers = {
        "Content-Range": f"bytes {start}-{end - 1}/{filesize}",
        "Content-Length": f"{len(data)}",
        "Accept-Ranges": "bytes",
    }
    return Response(
        content=data,
        status_code=206,
        media_type="audio/wav",
        headers=headers,
    )


@audio_router.get("/box/")
async def get_box_audio(
    session: Session,
    settings: WhombatSettings,
    recording_uuid: UUID,
    start_time: float,
    end_time: float,
    low_freq: float,
    high_freq: float,
    stft_parameters: Annotated[
        schemas.STFTParameters,
        Depends(schemas.STFTParameters),
    ],
    speed: float = 1,
) -> Response:
    """Get the audio inside a time-frequency box of a recording.

    The audio is isolated by masking the STFT of the recording to the box
    and inverting it. Pass the STFT parameters of the spectrogram on which
    the box was drawn so that the mask matches what the user sees.

    Parameters
    ----------
    session
        Database session.
    settings
        Whombat settings.
    recording_uuid
        The UUID of the recording.
    start_time, end_time
        Box time limits in seconds.
    low_freq, high_freq
        Box frequency limits in Hz.
    stft_parameters
        Window size (seconds), overlap (fraction) and window function.
    speed
        Playback speed. The WAV header sample rate is multiplied by this
        factor, so values below 1 slow down and lower the pitch (useful for
        ultrasound).

    Returns
    -------
    Response
        A WAV file with the audio inside the box.
    """
    if end_time <= start_time or high_freq <= low_freq or speed <= 0:
        raise HTTPException(
            status_code=422,
            detail=(
                "Expected start_time < end_time, low_freq < high_freq "
                "and speed > 0."
            ),
        )

    recording = await api.recordings.get(session, recording_uuid)

    samples, samplerate = api.load_box_audio(
        recording,
        start_time=start_time,
        end_time=end_time,
        low_freq=low_freq,
        high_freq=high_freq,
        stft_parameters=stft_parameters,
        audio_dir=settings.audio_dir,
    )

    buffer = BytesIO()
    sf.write(
        buffer,
        samples,
        int(samplerate * speed),
        format="WAV",
        subtype="PCM_16",
    )
    return Response(content=buffer.getvalue(), media_type="audio/wav")


@audio_router.get("/download/")
async def download_recording_audio(
    session: Session,
    settings: WhombatSettings,
    recording_uuid: UUID,
    audio_parameters: Annotated[
        schemas.AudioParameters,
        Depends(schemas.AudioParameters),
    ],
    start_time: float | None = None,
    end_time: float | None = None,
) -> StreamingResponse:
    """Get audio for a recording.

    Parameters
    ----------
    session
        Database session.
    settings
        Whombat settings.
    recording_uuid
        The UUID of the recording.
    start_time
        The start time of the audio to return, by default None. If None, the
        audio will start at the beginning of the recording.
    end_time
        The end time of the audio to return, by default None. If None, the
        audio will end at the end of the recording.
    audio_parameters
        Audio parameters to use when processing the audio. Includes
        resampling and filtering parameters.

    Returns
    -------
    Response
        The audio file.
    """
    recording = await api.recordings.get(session, recording_uuid)

    audio = api.load_audio(
        recording,
        start_time=start_time,
        end_time=end_time,
        audio_parameters=audio_parameters,
        audio_dir=settings.audio_dir,
    )

    # Get the samplerate and recording ID.
    samplerate = int(1 / audio.time.attrs["step"])
    id = audio.attrs["recording_id"]

    # Write the audio to a buffer.
    buffer = BytesIO()
    sf.write(buffer, audio.data, samplerate, format="WAV")
    buffer.seek(0)

    # Return the audio.
    return StreamingResponse(
        content=buffer,
        media_type="audio/wav",
        headers={"Content-Disposition": f"attachment; filename={id}.wav"},
    )
