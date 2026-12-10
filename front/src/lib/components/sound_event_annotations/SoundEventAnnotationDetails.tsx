import { PauseIcon, PlayIcon } from "@/lib/components/icons";
import Button from "@/lib/components/ui/Button";
import {
  DescriptionData,
  DescriptionTerm,
} from "@/lib/components/ui/Description";
import { H4 } from "@/lib/components/ui/Headings";
import type { SoundEventAnnotation } from "@/lib/types";

export default function SoundEventAnnotationDetails({
  soundEventAnnotation,
  canPlayBox = false,
  isPlayingBox = false,
  onTogglePlayBox,
}: {
  soundEventAnnotation: SoundEventAnnotation;
  /** Whether the audio inside the sound event's box can be played. */
  canPlayBox?: boolean;
  /** Whether the audio inside the box is playing. */
  isPlayingBox?: boolean;
  /** Start or stop playing the audio inside the box. */
  onTogglePlayBox?: () => void;
}) {
  return (
    <div className="flex flex-col gap-2">
      <H4 className="text-center">Sound Event Details</H4>
      {canPlayBox && onTogglePlayBox != null ? (
        <Button
          mode="outline"
          variant="primary"
          padding="px-2 py-1"
          className="self-center"
          onClick={onTogglePlayBox}
          title="Play only the sound inside the bounding box"
        >
          {isPlayingBox ? (
            <PauseIcon className="inline-block mr-1 w-5 h-5" />
          ) : (
            <PlayIcon className="inline-block mr-1 w-5 h-5" />
          )}
          {isPlayingBox ? "Stop" : "Play box"}
        </Button>
      ) : null}
      <div className="flex flex-row flex-wrap gap-4">
        <div className="flex flex-col mr-4">
          <DescriptionTerm>Geometry Type</DescriptionTerm>
          <DescriptionData>
            {soundEventAnnotation.sound_event.geometry_type}
          </DescriptionData>
        </div>
        {soundEventAnnotation.sound_event.features?.map((feature) => (
          <div key={feature.name}>
            <DescriptionTerm>{feature.name}</DescriptionTerm>
            <DescriptionData>{feature.value.toLocaleString()}</DescriptionData>
          </div>
        ))}
      </div>
    </div>
  );
}
