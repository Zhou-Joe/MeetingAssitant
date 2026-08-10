// Placeholder for Phase 2. Full transcript view + edit + export built there.
import { useParams } from "react-router-dom";

export default function MeetingDetail() {
  const { id } = useParams();
  return (
    <div>
      <h1 className="text-xl font-semibold mb-4">Meeting #{id}</h1>
      <p className="text-neutral-500">
        Transcript, speaker labels, edit, and export arrive in Phase 2.
      </p>
    </div>
  );
}
