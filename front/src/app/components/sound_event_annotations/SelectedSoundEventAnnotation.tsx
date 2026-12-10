import useSoundEventAnnotation from "@/app/hooks/api/useSoundEventAnnotation";
import useSoundEventBoxAudio from "@/app/hooks/audio/useSoundEventBoxAudio";
import useStore from "@/app/store";
import SelectedSoundEventAnnotationBase from "@/lib/components/sound_event_annotations/SelectedSoundEventAnnotation";
import type {
  Recording,
  SoundEventAnnotation,
  SpectrogramSettings,
} from "@/lib/types";

import ProjectTagSearch from "../tags/ProjectTagsSearch";

export default function SelectedSoundEventAnnotation({
  soundEventAnnotation,
  recording,
  speed,
  spectrogramSettings,
  onPlayBox,
}: {
  soundEventAnnotation: SoundEventAnnotation;
  /** Recording of the annotation; needed to play the box audio. */
  recording?: Recording;
  /** Playback speed of the box audio. */
  speed?: number;
  /** Settings of the spectrogram on which the box was drawn. */
  spectrogramSettings?: SpectrogramSettings;
  /** Called when box playback starts. */
  onPlayBox?: () => void;
}) {
  const tagColorFn = useStore((state) => state.getTagColor);

  const { data, addTag, removeTag, addNote, updateNote, removeNote } =
    useSoundEventAnnotation({
      uuid: soundEventAnnotation.uuid,
      soundEventAnnotation,
    });

  const boxAudio = useSoundEventBoxAudio({
    soundEventAnnotation: data || soundEventAnnotation,
    recording,
    speed,
    spectrogramSettings,
    onPlay: onPlayBox,
  });

  return (
    <SelectedSoundEventAnnotationBase
      soundEventAnnotation={data || soundEventAnnotation}
      onAddSoundEventAnnotationTag={addTag.mutate}
      onDeleteSoundEventAnnotationTag={removeTag.mutate}
      TagSearchBar={ProjectTagSearch}
      tagColorFn={tagColorFn}
      onCreateSoundEventAnnotationNote={addNote.mutate}
      onUpdateSoundEventAnnotationNote={(note, data) =>
        updateNote.mutate({ note, data })
      }
      onDeleteSoundEventAnnotationNote={removeNote.mutate}
      canPlayBox={boxAudio.canPlay}
      isPlayingBox={boxAudio.isPlaying}
      onTogglePlayBox={boxAudio.togglePlay}
    />
  );
}
