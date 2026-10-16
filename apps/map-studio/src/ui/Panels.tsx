import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { NavNode, Proposal, SceneNode } from "../api/types";
import { splitAliases } from "../edit/places";

export function ProposalPanel({
  proposal,
  draftId,
  canDecide,
  nearby,
  onDecide,
}: {
  proposal: Proposal;
  draftId: string;
  canDecide: boolean;
  nearby: SceneNode[];
  onDecide: (
    decision: "accept" | "reject" | "merge",
    name?: string,
    target?: string,
  ) => void;
}) {
  const [img, setImg] = useState("");
  const [name, setName] = useState(
    proposal.label[0].toUpperCase() + proposal.label.slice(1),
  );
  const [target, setTarget] = useState("");
  useEffect(() => {
    let url = "";
    api
      .blobUrl(api.cropUrl(draftId, proposal.id))
      .then((u) => {
        url = u;
        setImg(u);
      })
      .catch(() => setImg(""));
    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [draftId, proposal.id]);
  const open = proposal.status === "proposed";
  return (
    <div>
      <p>
        <strong>Proposed: {proposal.label}</strong>{" "}
        <span className="muted">({proposal.status})</span>
      </p>
      {img ? (
        <img
          src={img}
          alt={`Best view of the proposed ${proposal.label}`}
          style={{ maxWidth: "100%" }}
        />
      ) : (
        <p className="muted">No image</p>
      )}
      <p className="muted">
        Seen in {proposal.n_views} views; detector score{" "}
        {proposal.score_max.toFixed(2)} (orders the queue, not a probability).
      </p>
      {canDecide && open && (
        <>
          <label>
            Name if accepted (<kbd>E</kbd>)
            <br />
            <input
              id="proposal-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </label>
          <div className="row">
            <button
              className="primary"
              onClick={() => onDecide("accept", name)}
            >
              Accept (A)
            </button>
            <button onClick={() => onDecide("reject")}>Reject (R)</button>
          </div>
          {nearby.length > 0 && (
            <div className="row">
              <select
                value={target}
                onChange={(e) => setTarget(e.target.value)}
                aria-label="Duplicate of"
              >
                <option value="">Duplicate of a place nearby</option>
                {nearby.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label}
                  </option>
                ))}
              </select>
              <button
                disabled={!target}
                onClick={() => onDecide("merge", undefined, target)}
              >
                Merge
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}

export function PlacePanel({
  place,
  canEdit,
  canRemove,
  onSave,
  onHidden,
  onRemove,
}: {
  place: SceneNode;
  canEdit: boolean;
  canRemove: boolean;
  onSave: (label: string, aliases: string[]) => void;
  onHidden: (hidden: boolean) => void;
  onRemove: () => void;
}) {
  const [label, setLabel] = useState(place.label);
  const [aliases, setAliases] = useState((place.aliases ?? []).join(", "));
  const hidden = place.knowledge?.access === "RESTRICTED";
  return (
    <div>
      <p>
        <strong>{place.kind === "ROOM" ? "Room" : "Place"}</strong>
        {place.verified_by && (
          <span className="muted"> checked by {place.verified_by}</span>
        )}
      </p>
      <label>
        Name
        <br />
        <input
          value={label}
          disabled={!canEdit}
          onChange={(e) => setLabel(e.target.value)}
        />
      </label>
      <br />
      <label>
        Also called (comma separated)
        <br />
        <input
          value={aliases}
          disabled={!canEdit}
          onChange={(e) => setAliases(e.target.value)}
        />
      </label>
      <div className="row">
        <button
          disabled={!canEdit}
          onClick={() => onSave(label, splitAliases(aliases))}
        >
          Apply name
        </button>
      </div>
      <div className="row">
        <label>
          <input
            type="checkbox"
            checked={hidden}
            disabled={!canEdit}
            onChange={(e) => onHidden(e.target.checked)}
          />{" "}
          Hidden from visitors
        </label>
      </div>
      {canRemove && (
        <div className="row">
          <button onClick={onRemove}>Remove place</button>
        </div>
      )}
    </div>
  );
}

export function RoomAdder({
  node,
  onAdd,
}: {
  node: NavNode;
  onAdd: (label: string, aliases: string[]) => void;
}) {
  const [label, setLabel] = useState("");
  const [aliases, setAliases] = useState("");
  return (
    <div>
      <h2>Add a room at node {node.id}</h2>
      <p className="muted">
        For rooms whose plates were not read, from the floor plan.
      </p>
      <label>
        Room name
        <br />
        <input
          value={label}
          onChange={(e) => setLabel(e.target.value)}
          placeholder="CR 503"
        />
      </label>
      <br />
      <label>
        Also called
        <br />
        <input
          value={aliases}
          onChange={(e) => setAliases(e.target.value)}
          placeholder="Classroom 503"
        />
      </label>
      <div className="row">
        <button
          disabled={!label.trim()}
          onClick={() => {
            onAdd(label, splitAliases(aliases));
            setLabel("");
            setAliases("");
          }}
        >
          Add room
        </button>
      </div>
    </div>
  );
}
