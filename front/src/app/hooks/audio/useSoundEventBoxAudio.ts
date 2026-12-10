import { useCallback, useMemo } from "react";

import api from "@/app/api";
import useAudio from "@/lib/hooks/audio/useAudio";
import type {
  Recording,
  SoundEventAnnotation,
  SpectrogramSettings,
} from "@/lib/types";

/** Time-frequency box of a sound event, or null if it has none. */
function getBox(soundEventAnnotation: SoundEventAnnotation) {
  const { geometry } = soundEventAnnotation.sound_event;
  if (geometry.type !== "BoundingBox") return null;
  const [startTime, lowFreq, endTime, highFreq] = geometry.coordinates;
  return { startTime, endTime, lowFreq, highFreq };
}

/**
 * Play only the audio inside the bounding box of a sound event annotation.
 *
 * The backend isolates the box by masking the STFT of the recording, using
 * the same STFT settings as the displayed spectrogram.
 */
export default function useSoundEventBoxAudio({
  soundEventAnnotation,
  recording,
  speed = 1,
  spectrogramSettings,
  onPlay,
}: {
  soundEventAnnotation: SoundEventAnnotation;
  recording?: Recording;
  /** Playback speed; use the main player's (recording-adjusted) speed. */
  speed?: number;
  spectrogramSettings?: SpectrogramSettings;
  /** Called when box playback starts, e.g. to pause the main player. */
  onPlay?: () => void;
}) {
  const box = useMemo(
    () => getBox(soundEventAnnotation),
    [soundEventAnnotation],
  );

  const url = useMemo(() => {
    if (box == null || recording == null) return "";
    return api.audio.getBoxUrl({
      recording,
      box,
      speed,
      spectrogramSettings,
    });
  }, [box, recording, speed, spectrogramSettings]);

  const audio = useAudio({ url, onPlay });

  const togglePlay = useCallback(() => {
    if (audio.isPlaying) {
      audio.stop();
    } else {
      audio.play();
    }
  }, [audio]);

  return {
    canPlay: url !== "",
    isPlaying: audio.isPlaying,
    togglePlay,
  };
}
