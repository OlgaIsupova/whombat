"""API functions to load audio."""

import struct
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal
from soundevent import audio, data
from soundevent.arrays import extend_dim, get_dim_step
from soundevent.audio.io import audio_to_bytes

from whombat import schemas

__all__ = [
    "extract_box",
    "load_audio",
    "load_box_audio",
    "load_clip_bytes",
]

CHUNK_SIZE = 512 * 1024
HEADER_FORMAT = "<4si4s4sihhiihh4si"
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)


def load_audio(
    recording: schemas.Recording,
    start_time: float | None = None,
    end_time: float | None = None,
    audio_dir: Path | None = None,
    audio_parameters: schemas.AudioParameters | None = None,
):
    """Load audio.

    Parameters
    ----------
    recording
        The recording to load audio from.
    start_time
        Start time in seconds.
    end_time
        End time in seconds.
    audio_dir
        The directory where the audio files are stored.
    audio_parameters
        Audio parameters.

    Returns
    -------
    bytes
        Audio data.
    """
    if audio_dir is None:
        audio_dir = Path().cwd()

    if audio_parameters is None:
        audio_parameters = schemas.AudioParameters()

    # Set start and end times.
    if start_time is None:
        start_time = 0.0

    if end_time is None:
        end_time = recording.duration

    clip = data.Clip(
        recording=data.Recording(
            uuid=recording.uuid,
            path=audio_dir / recording.path,
            duration=recording.duration,
            samplerate=recording.samplerate,
            channels=recording.channels,
            time_expansion=recording.time_expansion,
        ),
        start_time=start_time,
        end_time=end_time,
    )

    if clip.start_time < 0:
        clip.start_time = 0

    # Load audio.
    wave = audio.load_clip(clip)

    if start_time < 0:
        wave = extend_dim(wave, "time", start=start_time)

    # Resample audio.
    if audio_parameters.resample:
        wave = audio.resample(wave, audio_parameters.samplerate)

    # Filter audio.
    if (
        audio_parameters.low_freq is not None
        or audio_parameters.high_freq is not None
    ):
        wave = audio.filter(
            wave,
            low_freq=audio_parameters.low_freq,
            high_freq=audio_parameters.high_freq,
            order=audio_parameters.filter_order,
        )

    return wave


def _box_profile(axis: np.ndarray, low: float, high: float, ramp: int):
    """Mask profile along one STFT axis.

    The profile is 1 for bins whose centre lies in ``[low, high]`` and decays
    to 0 with a raised cosine over ``ramp`` bins on each side. If the
    interval is narrower than one bin, the nearest bin is kept.
    """
    size = len(axis)
    lo = int(np.searchsorted(axis, low, side="left"))
    hi = int(np.searchsorted(axis, high, side="right")) - 1
    if hi < lo:
        lo = hi = int(
            np.clip(np.argmin(np.abs(axis - (low + high) / 2)), 0, size - 1)
        )

    idx = np.arange(size)
    profile = ((idx >= lo) & (idx <= hi)).astype(float)
    if ramp > 0:
        dist = np.where(idx < lo, lo - idx, idx - hi)
        edge = (dist > 0) & (dist <= ramp)
        profile[edge] = 0.5 * (1 + np.cos(np.pi * dist[edge] / (ramp + 1)))
    return profile


def extract_box(
    samples: np.ndarray,
    samplerate: float,
    start_time: float,
    end_time: float,
    low_freq: float,
    high_freq: float,
    window_size: float = 0.025,
    overlap: float = 0.5,
    window: str = "hann",
    ramp_frames: int = 2,
    ramp_bins: int = 2,
) -> np.ndarray:
    """Extract the audio inside a time-frequency box of a signal.

    The complex STFT of the signal is multiplied by a rectangular mask with
    raised-cosine edges covering the box, inverted with overlap-add, and
    cropped to the box duration.

    Parameters
    ----------
    samples
        Audio array with shape ``(time, channel)``.
    samplerate
        Sample rate in Hz.
    start_time, end_time
        Box time limits in seconds, relative to the first sample.
    low_freq, high_freq
        Box frequency limits in Hz.
    window_size
        STFT window size in seconds.
    overlap
        STFT window overlap as a fraction of the window size.
    window
        STFT window function (any name accepted by
        ``scipy.signal.get_window``).
    ramp_frames, ramp_bins
        Width of the cosine taper outside the box, in STFT frames and
        frequency bins. Use 0 for a hard mask (more ringing).

    Returns
    -------
    np.ndarray
        Audio inside the box, with shape ``(time, channel)``.
    """
    if end_time <= start_time:
        raise ValueError("end_time must be greater than start_time.")
    if high_freq <= low_freq:
        raise ValueError("high_freq must be greater than low_freq.")

    num_samples = samples.shape[0]
    nperseg = max(int(window_size * samplerate), 2)
    # Same rounding as the spectrograms shown in the app.
    hop_size = (1 - overlap) * window_size
    noverlap = min(int((window_size - hop_size) * samplerate), nperseg - 1)
    if not signal.check_NOLA(window, nperseg, noverlap):
        # The STFT cannot be inverted with this window and overlap.
        noverlap = nperseg // 2

    stft_kwargs = dict(
        fs=samplerate,
        window=window,
        nperseg=nperseg,
        noverlap=noverlap,
    )
    # Channels first, time last: Z has shape (channel, frequency, frame).
    freqs, times, spec = signal.stft(
        samples.T,
        boundary="zeros",
        padded=True,
        **stft_kwargs,
    )

    mask = np.outer(
        _box_profile(freqs, low_freq, high_freq, ramp_bins),
        _box_profile(times, start_time, end_time, ramp_frames),
    )

    _, filtered = signal.istft(spec * mask, boundary=True, **stft_kwargs)
    filtered = np.atleast_2d(filtered)[:, :num_samples]

    start = max(int(round(start_time * samplerate)), 0)
    end = min(int(round(end_time * samplerate)), num_samples)
    return filtered[:, start:end].T


def load_box_audio(
    recording: schemas.Recording,
    start_time: float,
    end_time: float,
    low_freq: float,
    high_freq: float,
    stft_parameters: schemas.STFTParameters | None = None,
    audio_dir: Path | None = None,
) -> tuple[np.ndarray, float]:
    """Load the audio inside a time-frequency box of a recording.

    Some audio is loaded on either side of the box so that the STFT frames
    at the box edges see real signal rather than zero padding.

    Parameters
    ----------
    recording
        The recording to load audio from.
    start_time, end_time
        Box time limits in seconds.
    low_freq, high_freq
        Box frequency limits in Hz.
    stft_parameters
        STFT parameters, ideally those of the spectrogram on which the box
        was drawn.
    audio_dir
        The directory where the audio files are stored.

    Returns
    -------
    samples
        Audio inside the box, with shape ``(time, channel)``.
    samplerate
        Sample rate of the returned audio in Hz.
    """
    if stft_parameters is None:
        stft_parameters = schemas.STFTParameters()

    window_size = stft_parameters.window_size
    hop_size = max((1 - stft_parameters.overlap) * window_size, 0)
    context = window_size + 4 * hop_size

    load_start = max(start_time - context, 0)
    load_end = min(end_time + context, recording.duration)

    wave = load_audio(
        recording,
        start_time=load_start,
        end_time=load_end,
        audio_dir=audio_dir,
    )
    samplerate = 1 / get_dim_step(wave, "time")
    samples = wave.transpose("time", "channel").data

    box_samples = extract_box(
        samples,
        samplerate,
        start_time=start_time - load_start,
        end_time=min(end_time, recording.duration) - load_start,
        low_freq=low_freq,
        high_freq=min(high_freq, samplerate / 2),
        window_size=window_size,
        overlap=stft_parameters.overlap,
        window=stft_parameters.window,
    )
    return box_samples, samplerate


BIT_DEPTH_MAP: dict[str, int] = {
    "PCM_S8": 8,
    "PCM_16": 16,
    "PCM_24": 24,
    "PCM_32": 32,
    "PCM_U8": 8,
    "FLOAT": 32,
    "DOUBLE": 64,
}


def load_clip_bytes(
    path: Path,
    start: int,
    speed: float = 1,
    frames: int = 8192,
    time_expansion: float = 1,
    start_time: float | None = None,
    end_time: float | None = None,
    bit_depth: int = 16,
) -> tuple[bytes, int, int, int]:
    """Load audio.

    Parameters
    ----------
    path
        The path to the audio file.
    start
        Start byte.
    speed
        The factor by which to speed up or slow down the audio.
        By default, it is 1.
    frames
        The number of audio frames to read at a time.
    time_expansion
        Time expansion factor of the audio. By default, it is 1.
    start_time
        The time in seconds at which to start reading the audio.
    end_time
        The time in seconds at which to stop reading the audio.
    bit_depth
        The bit depth of the resulting audio. By default, it is 16 bits.

    Returns
    -------
    bytes
        Loaded audio data in bytes
    start
        Start byte
    end
        End byte
    filesize
        Total size of clip in bytes.
    """
    with sf.SoundFile(path) as sf_file:
        samplerate = int(sf_file.samplerate * time_expansion)
        channels = sf_file.channels

        # Calculate start and end frames based on start and end times
        # to ensure that the requested piece of audio is loaded.
        if start_time is None:
            start_time = 0
        start_frame = int(start_time * samplerate)

        end_frame = sf_file.frames
        if end_time is not None:
            end_frame = int(end_time * samplerate)

        # Calculate the total number of frames and the size of the audio
        # data in bytes.
        total_frames = end_frame - start_frame
        bytes_per_frame = channels * bit_depth // 8
        filesize = total_frames * bytes_per_frame

        # Compute the offset, which is the frame at which to start reading
        # the audio data.
        offset = start_frame
        if start != 0:
            # When the start byte is not 0, calculate the offset in frames
            # and add it to the start frame. Note that we need to
            # remove the size of the header from the start byte to correctly
            # calculate the offset in frames.
            offset_frames = (start - HEADER_SIZE) // bytes_per_frame
            offset += offset_frames

        # Make sure that the number of frames to read is not greater than
        # the number of frames requested.
        frames = min(frames, end_frame - offset)

        sf_file.seek(offset)
        audio_data = sf_file.read(frames, fill_value=0, always_2d=True)

        # Convert the audio data to raw bytes
        audio_bytes = audio_to_bytes(
            audio_data,
            samplerate=samplerate,
            bit_depth=bit_depth,
        )

        # Generate the WAV header if the start byte is 0 and
        # append to the start of the audio data.
        if start == 0:
            header = generate_wav_header(
                samplerate=int(samplerate * speed),
                channels=channels,
                data_size=filesize,
                bit_depth=bit_depth,
            )
            audio_bytes = header + audio_bytes

        return (
            audio_bytes,
            start,
            start + len(audio_bytes),
            filesize + HEADER_SIZE,
        )


def generate_wav_header(
    samplerate: int,
    channels: int,
    data_size: int,
    bit_depth: int = 16,
) -> bytes:
    """Generate the data of a WAV header.

    This function generates the data of a WAV header according to the
    given parameters. The WAV header is a 44-byte string that contains
    information about the audio data, such as the sample rate, the
    number of channels, and the number of samples. The WAV header
    assumes that the audio data is PCM encoded.

    Parameters
    ----------
    samplerate
        Sample rate in Hz.
    channels
        Number of channels.
    samples
        Number of samples.
    bit_depth
        The number of bits per sample. By default, it is 16 bits.

    Notes
    -----
    The structure of the WAV header is described in
    (WAV PCM soundfile format)[http://soundfile.sapp.org/doc/WaveFormat/].
    """
    byte_rate = samplerate * channels * bit_depth // 8
    block_align = channels * bit_depth // 8

    return struct.pack(
        HEADER_FORMAT,
        b"RIFF",  # RIFF chunk id
        data_size + 36,  # Size of the entire file minus 8 bytes
        b"WAVE",  # RIFF chunk id
        b"fmt ",  # fmt chunk id
        16,  # Size of the fmt chunk
        1,  # Audio format (3 corresponds to float)
        channels,  # Number of channels
        samplerate,  # Sample rate in Hz
        byte_rate,  # Byte rate
        block_align,  # Block align
        bit_depth,  # Number of bits per sample
        b"data",  # data chunk id
        data_size,  # Size of the data chunk
    )
