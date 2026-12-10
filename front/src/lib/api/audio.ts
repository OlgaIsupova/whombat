import { DEFAULT_AUDIO_SETTINGS } from "@/lib/constants";
import * as schemas from "@/lib/schemas";
import type * as types from "@/lib/types";

const DEFAULT_ENDPOINTS = {
  download: "/api/v1/audio/download/",
  stream: "/api/v1/audio/stream/",
  box: "/api/v1/audio/box/",
};

export function registerAudioAPI({
  endpoints = DEFAULT_ENDPOINTS,
  baseUrl = "",
}: {
  endpoints?: typeof DEFAULT_ENDPOINTS;
  baseUrl?: string;
}) {
  function getStreamUrl({
    recording,
    speed = 1,
    startTime,
    endTime,
  }: {
    recording: types.Recording;
    speed?: number;
    startTime?: number;
    endTime?: number;
  }) {
    // Get url
    const params: Record<string, string> = {
      recording_uuid: recording.uuid,
    };

    if (speed != null) {
      params["speed"] = speed.toString();
    }
    if (startTime != null) {
      params["start_time"] = startTime.toString();
    }
    if (endTime != null) {
      params["end_time"] = endTime.toString();
    }

    const urlparams = new URLSearchParams(params);
    return `${baseUrl}${endpoints.stream}?${urlparams}`;
  }

  function getDownloadUrl({
    recording,
    segment,
    parameters = DEFAULT_AUDIO_SETTINGS,
  }: {
    recording: types.Recording;
    segment?: types.Interval;
    parameters?: types.AudioSettings;
  }) {
    // Validate parameters
    const parsed_params = schemas.AudioSettingsSchema.parse(parameters);

    if (segment != null) {
      segment = schemas.IntervalSchema.parse(segment);
    }

    // Construct query
    const query = {
      recording_uuid: recording.uuid,
      start_time: segment?.min,
      end_time: segment?.max,
      ...parsed_params,
    };

    const params = new URLSearchParams(
      Object.fromEntries(
        Object.entries(query)
          .filter(([_, value]) => value != null)
          .map(([key, value]) => [key, value?.toString() || ""]),
      ),
    );

    // Get url
    return `${baseUrl}${endpoints.download}?${params}`;
  }

  /** URL of the audio inside a time-frequency box of a recording.
   *
   * Pass the STFT settings of the spectrogram on which the box was drawn so
   * that the backend masks the same time-frequency grid the user sees.
   */
  function getBoxUrl({
    recording,
    box,
    speed = 1,
    spectrogramSettings,
  }: {
    recording: types.Recording;
    box: {
      startTime: number;
      endTime: number;
      lowFreq: number;
      highFreq: number;
    };
    speed?: number;
    spectrogramSettings?: Pick<
      types.SpectrogramSettings,
      "window_size" | "overlap" | "window"
    >;
  }) {
    const params: Record<string, string> = {
      recording_uuid: recording.uuid,
      start_time: box.startTime.toString(),
      end_time: box.endTime.toString(),
      low_freq: box.lowFreq.toString(),
      high_freq: box.highFreq.toString(),
      speed: speed.toString(),
    };

    if (spectrogramSettings != null) {
      params["window_size"] = spectrogramSettings.window_size.toString();
      params["overlap"] = spectrogramSettings.overlap.toString();
      params["window"] = spectrogramSettings.window;
    }

    const urlparams = new URLSearchParams(params);
    return `${baseUrl}${endpoints.box}?${urlparams}`;
  }

  return {
    getBoxUrl,
    getDownloadUrl,
    getStreamUrl,
  } as const;
}
