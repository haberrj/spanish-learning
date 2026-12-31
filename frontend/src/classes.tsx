import { useState } from "react";
import { Audio, bands, Field, Title, useStudio } from "./core";
import { Act, Form, Input, List, Row, SelectTabs, useArea } from "./shared";

function Unit({ u }: { u: Row }) {
  return (
    <>
      <small>Week {u.week}</small>
      <p dir="auto">{u.text}</p>
      {u.audio && (
        <>
          <Audio text={u.audio} />
          <details>
            <summary>Transcript</summary>
            <p dir="auto">{u.audio}</p>
          </details>
        </>
      )}
      <strong dir="auto">{u.question}</strong>
    </>
  );
}

function Study({
  record: r,
  act,
  assignment = false,
}: {
  record: Row;
  act: Act;
  assignment?: boolean;
}) {
  const rev = r.lesson;
  if (!rev) return <p>Lesson suspended.</p>;
  return (
    <section className="card stack">
      <small>
        {assignment ? "Assignment" : "Course"} · {bands[rev.band]} · version{" "}
        {rev.version}
      </small>
      <h2>{rev.title}</h2>
      <p>{rev.objective}</p>
      {rev.units.map((u: Row, index: number) => (
        <details key={index}>
          <summary>
            Exercise {index + 1}{" "}
            {r.completed.includes(index) ? "· Complete" : ""}
          </summary>
          <Unit u={u} />
          {!r.completed.includes(index) && (
            <Form
              label="Check answer"
              submit={(v) =>
                act("complete", {
                  ...v,
                  revision: rev.id,
                  index,
                  assignment: assignment ? r.id : undefined,
                })
              }
            >
              <Input name="answer" label="Your answer" />
            </Form>
          )}
        </details>
      ))}
      <small>Source · {rev.rights}</small>
      {r.feedback && <p>Feedback · {r.feedback}</p>}
      {r.awarded && (
        <>
          <a href={"/verify/" + r.id}>Verify completion</a>
          <small>
            All exercises passed. This record carries no accreditation.
          </small>
          {!assignment && !r.review && (
            <Form
              label="Submit review"
              submit={(d) => act("review", { ...d, id: r.id })}
            >
              <label>
                Rating
                <select name="stars">
                  {[5, 4, 3, 2, 1].map((n) => (
                    <option key={n}>{n}</option>
                  ))}
                </select>
              </label>
              <Input name="text" label="Your review" />
            </Form>
          )}
          {!assignment && r.review && (
            <small>Your review · {r.review.status}</small>
          )}
          {!assignment && r.review?.status === "blocked" && (
            <Form
              label="Appeal review decision"
              submit={(d) => act("appeal", { ...d, id: r.review.id })}
            >
              <Input name="text" label="Why should the moderator reconsider?" />
            </Form>
          )}
        </>
      )}
    </section>
  );
}

function Editor({ data, act }: { data: Row; act: Act }) {
  const { s } = useStudio();
  const blank = { week: 1, text: "", question: "", answer: "", audio: "" };
  const fresh = {
    title: "",
    objective: "",
    band: 1,
    units: [blank],
    rights: "",
  };
  const [draft, replace] = useState<Row>(fresh);
  const [reviewed, approve] = useState(false);
  function set(next: Row) {
    approve(false);
    replace(next);
  }
  const change = (x: Row) => set({ ...draft, ...x });
  const update = (i: number, x: Row) =>
    change({
      units: draft.units.map((u: Row, j: number) =>
        i === j ? { ...u, ...x } : u,
      ),
    });
  const versions = data.courses.flatMap((c: Row) => c.versions);
  return (
    <div className="stack">
      <section className="card stack">
        <div className="row spread">
          <h2>Authoring studio</h2>
          <button className="light" onClick={() => set(fresh)}>
            New course
          </button>
        </div>
        {versions.length > 0 && (
          <label>
            Edit a previous version
            <select
              value={draft.id || ""}
              onChange={(e) =>
                set(versions.find((r: Row) => r.id === e.target.value) || fresh)
              }
            >
              <option value="">New course</option>
              {versions.map((r: Row) => (
                <option key={r.id} value={r.id}>
                  {r.title} · v{r.version}
                </option>
              ))}
            </select>
          </label>
        )}
        <Field
          label="CEFR band"
          value={bands[draft.band]}
          options={bands}
          onChange={(v) => change({ band: bands.indexOf(v) })}
        />
        {s.capabilities.exercise && (
          <details>
            <summary>Generate an editable AI draft</summary>
            <Form
              label="Generate draft"
              submit={(v) =>
                act(
                  "draft",
                  { topic: v.topic, rights: true, band: draft.band },
                  (x) => set({ ...x, rights: "" }),
                )
              }
            >
              <Input name="topic" label="Original lesson idea" />
              <label>
                <input type="checkbox" required /> I have rights to this prompt.
                Generation uses my AI allowance.
              </label>
            </Form>
          </details>
        )}
        {["title", "objective", "rights"].map((k, i) => (
          <label key={k}>
            {
              [
                "Course title",
                "Learning objective",
                "Source and permission to use this material",
              ][i]
            }
            <input
              value={draft[k]}
              onChange={(e) => change({ [k]: e.target.value })}
            />
          </label>
        ))}
        {draft.units.map((u: Row, i: number) => (
          <fieldset className="stack" key={i}>
            <legend>Exercise {i + 1}</legend>
            <label>
              Week
              <input
                type="number"
                min="1"
                max="52"
                value={u.week}
                onChange={(e) => update(i, { week: +e.target.value })}
              />
            </label>
            {["text", "audio", "question", "answer"].map((k, j) => (
              <label key={k}>
                {
                  [
                    "Lesson text",
                    "Spoken script and transcript (optional)",
                    "Question",
                    "Accepted answer",
                  ][j]
                }
                <textarea
                  value={u[k] || ""}
                  onChange={(e) => update(i, { [k]: e.target.value })}
                />
              </label>
            ))}
            <details>
              <summary>Student preview</summary>
              <Unit u={u} />
            </details>
            {draft.units.length > 1 && (
              <button
                className="link"
                onClick={() =>
                  change({
                    units: draft.units.filter((_: Row, j: number) => i !== j),
                  })
                }
              >
                Remove exercise
              </button>
            )}
          </fieldset>
        ))}
        <button
          className="light"
          onClick={() => change({ units: [...draft.units, blank] })}
        >
          Add exercise
        </button>
        <Form
          key={draft.id || "new"}
          label="Save private revision"
          submit={() =>
            act(
              "save",
              { ...draft, id: draft.course, approved: reviewed },
              () => set(fresh),
            )
          }
        >
          <label>
            <input
              type="checkbox"
              required
              checked={reviewed}
              onChange={(e) => approve(e.target.checked)}
            />{" "}
            I reviewed the content, answer keys, accessibility and rights.
          </label>
        </Form>
      </section>
      {data.courses.map((c: Row) => (
        <section className="card stack" key={c.id}>
          <h3>
            {c.versions[0].title} · {c.status}
          </h3>
          {c.sales.map((v: Row) => (
            <p key={v.currency}>
              {v.count} sales · {v.gross} {v.currency} minor units · {v.fees}{" "}
              fees
            </p>
          ))}
          <Form
            label="Submit listing for moderation"
            submit={(v) => act("publish", v)}
          >
            <List
              label="Release"
              name="id"
              rows={c.versions.map((v: Row) => ({
                id: v.id,
                title: v.title + " · v" + v.version,
              }))}
            />
            <Input
              name="price"
              type="number"
              label="Price in minor units · enter 0 for free"
            />
            <label>
              Currency for paid content
              <select name="currency">
                <option value="">Free</option>
                {data.currencies.map((v: string) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </label>
          </Form>
          <button
            className="light"
            onClick={() =>
              act("publish", { id: c.versions[0].id, private: true, price: 0 })
            }
          >
            Keep private
          </button>
          {c.status === "blocked" && (
            <Form
              label="Appeal"
              submit={(d) => act("appeal", { ...d, id: c.id })}
            >
              <Input name="text" label="Reason" />
            </Form>
          )}
        </section>
      ))}
    </div>
  );
}
function Manage({ data, act }: { data: Row; act: Act }) {
  const rooms = data.rooms.filter((r: Row) => r.manage);
  const releases = data.courses.flatMap((c: Row) =>
    c.versions.map((v: Row) => ({
      id: v.id,
      title: v.title + " · v" + v.version,
    })),
  );
  return (
    <div className="grid2">
      <section className="stack card">
        <h2>School</h2>
        <Form label="Create school" submit={(v) => act("school", v)}>
          <Input name="name" label="School name" />
          <Input name="seats" label="Seat limit" type="number" />
        </Form>
        {data.schools.length > 0 && (
          <Form label="Create class" submit={(v) => act("room", v)}>
            <List label="School" name="school" rows={data.schools} />
            <Input name="title" label="Class title" />
            <Input
              name="teacher"
              optional
              label="Teacher username · leave blank for yourself"
            />
          </Form>
        )}
        {data.rooms.map((r: Row) => (
          <div className="line" key={r.id}>
            <b>
              {r.school} · {r.title}
            </b>
            <small>
              {r.seats} learners · {r.xp} total XP
            </small>
          </div>
        ))}
      </section>
      <section className="card stack">
        <h2>Students</h2>
        {!!rooms.length && (
          <Form label="Invite student" submit={(v) => act("invite", v)}>
            <List label="Class" name="room" rows={rooms} />
            <Input name="student" label="Username" />
          </Form>
        )}
        {!!rooms.length && !!releases.length && (
          <Form label="Assign to active class" submit={(v) => act("assign", v)}>
            <List label="Class" name="room" rows={rooms} />
            <List name="revision" label="Release" rows={releases} />
          </Form>
        )}
        {data.students.map((m: Row) => (
          <details key={m.id}>
            <summary>
              {m.name} · {data.rooms.find((r: Row) => r.id === m.room)?.title} ·{" "}
              {m.xp} XP
            </summary>
            <p>
              {Object.entries(m.scores)
                .map(([k, v]) => k + " " + v)
                .join(" · ")}
            </p>
            {rooms.some((r: Row) => r.id === m.room) && (
              <>
                {!!releases.length && (
                  <Form
                    label="Assign individually"
                    submit={(v) => act("assign", { ...v, id: m.id })}
                  >
                    <List name="revision" label="Release" rows={releases} />
                  </Form>
                )}
                {data.assignments
                  .filter((x: Row) => x.member === m.id)
                  .map((x: Row) => (
                    <Form
                      key={x.id}
                      label="Send feedback"
                      submit={(v) => act("feedback", { id: x.id, ...v })}
                    >
                      <p>
                        {x.title} · {x.done ? "Complete" : "Assigned"}
                      </p>
                      <Input
                        name="text"
                        value={x.feedback}
                        label="Teacher feedback"
                      />
                    </Form>
                  ))}
              </>
            )}
          </details>
        ))}
      </section>
      <section className="card stack">
        <h2>Teacher profile</h2>
        <Form label="Save for verification" submit={(v) => act("bio", v)}>
          <Input name="bio" label="Public biography" value={data.bio} />
        </Form>
        {data.verified && data.billing && (
          <button onClick={() => act("onboard")}>
            {data.payouts ? "Update payments" : "Set up seller payouts"}
          </button>
        )}
      </section>
    </div>
  );
}
export function Classes() {
  const { s } = useStudio();
  const { data, act, notice } = useArea("classes");
  const tabs = [
    "Learning",
    "Catalog",
    "Schedule",
    ...(s.account.teacher ? ["Manage", "Studio"] : []),
  ];
  const [tab, set] = useState(tabs[0]);
  return (
    <div className="stack">
      <Title title="Classes" tag={s.pack.name} />
      <SelectTabs tabs={tabs} active={tab} set={set} />
      {notice}
      {data.rooms && (
        <>
          {tab === "Learning" && (
            <>
              {!data.memberships.length && !data.enrolled.length && (
                <section className="card">
                  <h2>Find a course</h2>
                  <p>
                    Explore the catalog or ask your teacher to invite your
                    username. You choose whether to share progress.
                  </p>
                  <button onClick={() => set("Catalog")}>
                    Explore courses
                  </button>
                </section>
              )}
              {data.memberships.map((m: Row) => (
                <section className="card stack" key={m.id}>
                  <h2>
                    {m.title} · {m.teacher}
                  </h2>
                  <p>
                    The class teacher and school owner can see your username,
                    skill estimates, XP and assigned work. Conversations and
                    personal notes stay private. Leaving removes access to
                    assignments.
                  </p>
                  <div className="row">
                    {m.status === "invited" && (
                      <button
                        onClick={() =>
                          act("accept", { id: m.id, consent: true })
                        }
                      >
                        Accept and share progress
                      </button>
                    )}
                    <button
                      className="light"
                      onClick={() => act("revoke", { id: m.id })}
                    >
                      {m.status === "active"
                        ? "Leave and revoke access"
                        : "Decline"}
                    </button>
                  </div>
                </section>
              ))}
              {data.assignments
                .filter((r: Row) => r.mine)
                .map((r: Row) => (
                  <Study key={r.id} record={r} act={act} assignment />
                ))}
              {data.enrolled.map((r: Row) => (
                <Study key={r.id} record={r} act={act} />
              ))}
            </>
          )}
          {tab === "Catalog" && (
            <>
              {!data.catalog.length && (
                <p>There are no approved courses in this language yet.</p>
              )}
              {data.catalog.map((c: Row) => (
                <section key={c.id} className="card stack">
                  <small>
                    {bands[c.band]} · {c.teacher} {c.verified && "· Verified"}
                  </small>
                  <h2>{c.title}</h2>
                  <p>{c.objective}</p>
                  <small>{c.bio}</small>
                  <button
                    disabled={!!c.price && !data.billing}
                    onClick={() =>
                      act(c.price ? "checkout" : "enroll", {
                        id: c.id,
                        version: c.version,
                        price: c.price,
                        currency: c.currency,
                      })
                    }
                  >
                    {c.price
                      ? c.price +
                        " " +
                        c.currency +
                        " minor units · " +
                        (data.billing ? "Checkout" : "Unavailable")
                      : "Enroll for free"}
                  </button>
                  {c.reviews.map((r: Row) => (
                    <div key={r.id}>
                      <p>
                        {r.stars}/5 · {r.text}
                      </p>
                      <button
                        className="link"
                        onClick={() => {
                          const text = prompt(
                            "Reason for reporting this review",
                          );
                          if (text) act("report", { id: r.id, text });
                        }}
                      >
                        Report review
                      </button>
                    </div>
                  ))}
                  <details>
                    <summary>Report content or copyright</summary>
                    <Form
                      label="Report"
                      submit={(d) => act("report", { ...d, id: c.id })}
                    >
                      <Input name="text" label="Reason" />
                    </Form>
                  </details>
                </section>
              ))}
              {data.billing && (
                <section className="card stack">
                  <h2>Billing</h2>
                  <p>Merchant · {data.merchant}</p>
                  {data.subscribe && !s.account.premium && (
                    <Form
                      label="Review subscription at checkout"
                      submit={(v) => act("checkout", v)}
                    >
                      <Input
                        name="referral"
                        label="Referral ID (optional)"
                        optional
                      />
                    </Form>
                  )}
                  {data.portal && (
                    <button onClick={() => act("portal")}>
                      Invoices and cancellation
                    </button>
                  )}
                  {data.orders.map((o: Row) => (
                    <p key={o.id}>
                      {o.revision__title || "Premium"} · {o.status} · {o.id}
                    </p>
                  ))}
                  <small>
                    Use Help for refund requests. Your referral ID is{" "}
                    {s.account.id}.
                  </small>
                </section>
              )}
            </>
          )}
          {tab === "Schedule" && (
            <section className="card stack">
              <h2>Class meetings</h2>
              <p>{Intl.DateTimeFormat().resolvedOptions().timeZone}</p>
              {data.rooms.some((r: Row) => r.manage) && (
                <Form
                  label="Offer availability"
                  submit={(v) =>
                    act("slot", {
                      ...v,
                      start: new Date(v.start).toISOString(),
                      premium: !!v.premium,
                    })
                  }
                >
                  <List
                    label="Class"
                    name="room"
                    rows={data.rooms.filter((r: Row) => r.manage)}
                  />
                  <Input
                    name="start"
                    type="datetime-local"
                    label="Local start"
                  />
                  <Input name="minutes" type="number" label="Minutes" />
                  <label>
                    <input name="premium" type="checkbox" /> Premium members
                    only
                  </label>
                </Form>
              )}
              {!data.slots.length && <p>No upcoming meetings.</p>}
              {data.slots.map((v: Row) => (
                <div className="line" key={v.id}>
                  <div>
                    {v.title} · {new Date(v.start).toLocaleString()}{" "}
                    {v.premium && " · Premium"}
                  </div>
                  {v.booked && (v.mine || v.manage) && (
                    <button onClick={() => act("join", { id: v.id })}>
                      Join
                    </button>
                  )}
                  {v.mine || v.manage ? (
                    <button
                      className="light"
                      onClick={() => act("cancel", { id: v.id })}
                    >
                      Cancel
                    </button>
                  ) : !v.booked ? (
                    <button onClick={() => act("book", { id: v.id })}>
                      Book
                    </button>
                  ) : (
                    <small>Booked</small>
                  )}
                </div>
              ))}
            </section>
          )}
          {tab === "Studio" && <Editor data={data} act={act} />}
          {tab === "Manage" && <Manage data={data} act={act} />}
        </>
      )}
    </div>
  );
}
