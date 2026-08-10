import { useParams, Link } from "react-router-dom";

/** Placeholder for Phase 2 — full transcript + edit + export built there. */
export default function MeetingDetail() {
  const { id } = useParams();
  return (
    <div className="mx-auto max-w-transcript w-full px-6 py-8">
      <Link to="/" className="instrument text-ash hover:text-bone transition">
        ← all meetings
      </Link>
      <h1 className="font-display text-3xl tracking-tightish mt-4">
        Meeting <span className="font-mono text-2xl text-ash">#{id}</span>
      </h1>
      <p className="instrument mt-2 text-ash">
        transcript, speaker labels, edit & export arrive in Phase 2
      </p>
    </div>
  );
}
