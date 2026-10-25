import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Knowledge, NavNode, Proposal, SceneNode } from "../api/types";
import { formatHours, parseHours, splitAliases } from "../edit/places";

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
    affordances?: string[],
  ) => void;
}) {
  const [img, setImg] = useState("");
  const [offers, setOffers] = useState((proposal.affordances ?? []).join(", "));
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
      {proposal.caption && <p>{proposal.caption}</p>}
      {proposal.shows !== undefined && (
        <p className="muted">
          {proposal.shows
            ? `The model agrees this is a ${proposal.label}.`
            : `The model does not think this is a ${proposal.label}.`}
        </p>
      )}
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
          <label>
            Offers visitors (comma separated)
            <br />
            <input
              value={offers}
              onChange={(e) => setOffers(e.target.value)}
              placeholder="drinking water"
            />
          </label>
          <div className="row">
            <button
              className="primary"
              onClick={() =>
                onDecide("accept", name, undefined, splitAliases(offers))
              }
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
  onAffordances,
  onKnowledge,
  onRemove,
  onSelectNode,
}: {
  place: SceneNode;
  canEdit: boolean;
  canRemove: boolean;
  onSave: (label: string, aliases: string[]) => void;
  onAffordances: (affordances: string[]) => void;
  onKnowledge: (k: Partial<Knowledge>) => void;
  onRemove: () => void;
  onSelectNode: () => void;
}) {
  const [label, setLabel] = useState(place.label);
  const [aliases, setAliases] = useState((place.aliases ?? []).join(", "));
  const [offers, setOffers] = useState((place.affordances ?? []).join(", "));
  return (
    <div>
      <p>
        <strong>{place.kind === "ROOM" ? "Room" : "Place"}</strong>
        {place.verified_by ? (
          <span className="muted"> checked by {place.verified_by}</span>
        ) : (
          <span className="muted"> not checked yet</span>
        )}
      </p>
      {place.caption && <p className="muted">{place.caption}</p>}
      <p className="muted">
        Floor {place.floor}, at graph node {place.nav_node}{" "}
        <button onClick={onSelectNode}>Select the node</button>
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
      <label>
        Offers visitors (comma separated; what the need service reads)
        <br />
        <input
          value={offers}
          disabled={!canEdit}
          onChange={(e) => setOffers(e.target.value)}
        />
      </label>
      <div className="row">
        <button
          disabled={!canEdit}
          onClick={() => onAffordances(splitAliases(offers))}
        >
          Apply offers
        </button>
      </div>
      <KnowledgeEditor
        knowledge={place.knowledge ?? {}}
        canEdit={canEdit}
        onKnowledge={onKnowledge}
      />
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

/** What the need service knows about a place (docs/08 section 6): hours,
 * services, who may enter, and how often it is free when no timetable says
 * otherwise. */
function KnowledgeEditor({
  knowledge: k,
  canEdit,
  onKnowledge,
}: {
  knowledge: Knowledge;
  canEdit: boolean;
  onKnowledge: (k: Partial<Knowledge>) => void;
}) {
  const [hours, setHours] = useState(formatHours(k.hours));
  const [services, setServices] = useState((k.services ?? []).join(", "));
  const [prior, setPrior] = useState(
    k.availability_prior == null ? "" : String(k.availability_prior),
  );
  const [problem, setProblem] = useState("");

  function apply() {
    try {
      const p = prior.trim() === "" ? null : Number(prior);
      if (p !== null && !(p >= 0 && p <= 1))
        throw new Error("Free most of the time should be from 0 to 1");
      const h = parseHours(hours);
      onKnowledge({
        hours: h.length ? h : null,
        services: splitAliases(services),
        availability_prior: p,
      });
      setProblem("");
    } catch (e) {
      setProblem(e instanceof Error ? e.message : String(e));
    }
  }

  return (
    <fieldset>
      <legend>What visitors are told</legend>
      <label>
        Opening hours, one rule per line (Mon-Fri 09:00-17:00)
        <br />
        <textarea
          rows={3}
          value={hours}
          disabled={!canEdit}
          onChange={(e) => setHours(e.target.value)}
        />
      </label>
      <br />
      <label>
        Services (comma separated)
        <br />
        <input
          value={services}
          disabled={!canEdit}
          onChange={(e) => setServices(e.target.value)}
        />
      </label>
      <br />
      <label>
        Who may enter{" "}
        <select
          value={k.access ?? "PUBLIC"}
          disabled={!canEdit}
          onChange={(e) =>
            onKnowledge({ access: e.target.value as Knowledge["access"] })
          }
        >
          <option value="PUBLIC">everyone</option>
          <option value="STAFF">staff only</option>
          <option value="RESTRICTED">hidden from visitors</option>
        </select>
      </label>
      <br />
      <label>
        Share of time free, 0 to 1 (blank if unknown){" "}
        <input
          inputMode="decimal"
          value={prior}
          disabled={!canEdit}
          onChange={(e) => setPrior(e.target.value)}
          style={{ width: 64 }}
        />
      </label>
      <p className="muted">
        {k.timetable_id
          ? `Timetable ${k.timetable_id} sets when it is busy.`
          : "No timetable."}
      </p>
      {problem && (
        <p className="error" role="alert">
          {problem}
        </p>
      )}
      <button disabled={!canEdit} onClick={apply}>
        Apply details
      </button>
    </fieldset>
  );
}
