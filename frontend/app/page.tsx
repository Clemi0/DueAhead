"use client";

import { useEffect, useMemo, useState } from "react";
import type {
  DailyCapacity,
  FieldProposal,
  PlanChange,
  PlanRequest,
  PlanResult,
  ReasonCode,
  ReplanResult,
  RiskState,
  Scenario,
  StudySession,
} from "@/lib/types";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const fieldLabels: Record<string, string> = {
  official_deadline: "Official deadline",
  grade_weight: "Grade weight",
  remaining_minutes: "Remaining effort",
};

const reasonLabels: Record<ReasonCode, string> = {
  early_deadline: "Earliest deadline",
  low_slack: "Low capacity slack",
  high_weight: "High grade impact",
  preserve_future_capacity: "Protects future capacity",
  missed_work_recovery: "Missed-work recovery",
};

const riskLabels: Record<RiskState, string> = {
  on_track: "On Track",
  tight: "Tight",
  at_risk: "At Risk",
  infeasible: "Infeasible",
};

function localISODate(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}

function formatDate(value: string, options?: Intl.DateTimeFormatOptions): string {
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
    ...options,
  }).format(new Date(`${value}T00:00:00Z`));
}

function formatMinutes(minutes: number): string {
  if (minutes < 60) return `${minutes}m`;
  const hours = Math.floor(minutes / 60);
  const remainder = minutes % 60;
  return remainder ? `${hours}h ${remainder}m` : `${hours}h`;
}

function displayValue(proposal: FieldProposal): string {
  if (proposal.field_name === "remaining_minutes") {
    return formatMinutes(Number(proposal.proposed_value));
  }
  if (proposal.field_name === "grade_weight") {
    return `${proposal.proposed_value}%`;
  }
  return formatDate(String(proposal.proposed_value), {
    weekday: "short",
    month: "short",
    day: "numeric",
  });
}

function RiskBadge({ state }: { state: RiskState }) {
  return <span className={`risk-badge ${state}`}>{riskLabels[state]}</span>;
}

function ExplanationPanel({ session }: { session: StudySession }) {
  const explanation = session.explanation;
  return (
    <details className="why-panel">
      <summary>Why now?</summary>
      <p>
        {session.title} carries {explanation.grade_weight}% of the course grade and
        has {formatMinutes(explanation.assessment_remaining_minutes)} remaining.
        This block leaves {explanation.days_remaining} day
        {explanation.days_remaining === 1 ? "" : "s"} before the official
        deadline.
      </p>
      <div className="reason-list">
        {explanation.reason_codes.map((reason) => (
          <span key={reason}>{reasonLabels[reason]}</span>
        ))}
      </div>
    </details>
  );
}

export default function Home() {
  const [scenario, setScenario] = useState<Scenario | null>(null);
  const [verified, setVerified] = useState<Set<string>>(new Set());
  const [capacities, setCapacities] = useState<DailyCapacity[]>([]);
  const [buffer, setBuffer] = useState(15);
  const [phase, setPhase] = useState<"verify" | "capacity" | "plan">("verify");
  const [plan, setPlan] = useState<PlanResult | null>(null);
  const [changes, setChanges] = useState<PlanChange[]>([]);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function loadScenario() {
      try {
        const response = await fetch(
          `${API_URL}/api/scenario?today=${localISODate()}`,
        );
        if (!response.ok) throw new Error("Could not load the sample scenario.");
        const data: Scenario = await response.json();
        setScenario(data);
        setCapacities(data.default_capacities);
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Something went wrong.");
      } finally {
        setLoading(false);
      }
    }
    void loadScenario();
  }, []);

  const allProposalIds = useMemo(
    () =>
      scenario?.assessment_drafts.flatMap((draft) =>
        draft.proposals.map((proposal) => proposal.id),
      ) ?? [],
    [scenario],
  );
  const allVerified =
    allProposalIds.length > 0 && allProposalIds.every((id) => verified.has(id));

  const planRequest: PlanRequest | null = scenario
    ? {
        scenario_id: scenario.id,
        today: scenario.today,
        verified_field_ids: [...verified],
        capacities,
        safety_buffer_percent: buffer,
        minimum_session_minutes: 30,
        maximum_session_minutes: 120,
      }
    : null;

  function toggleVerified(id: string) {
    setVerified((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function updateCapacity(index: number, patch: Partial<DailyCapacity>) {
    setCapacities((current) =>
      current.map((capacity, itemIndex) =>
        itemIndex === index ? { ...capacity, ...patch } : capacity,
      ),
    );
  }

  async function generatePlan() {
    if (!planRequest) return;
    setWorking(true);
    setError(null);
    try {
      const response = await fetch(`${API_URL}/api/plan`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(planRequest),
      });
      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.detail ?? "The plan could not be generated.");
      }
      const data: PlanResult = await response.json();
      setPlan(data);
      setChanges([]);
      setPhase("plan");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Something went wrong.");
    } finally {
      setWorking(false);
    }
  }

  async function markMissed(sessionId: string) {
    if (!planRequest || !plan) return;
    setWorking(true);
    setError(null);
    try {
      const response = await fetch(`${API_URL}/api/replan`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          plan_request: planRequest,
          current_plan: plan,
          missed_session_id: sessionId,
        }),
      });
      if (!response.ok) {
        const data = await response.json();
        throw new Error(data.detail ?? "The plan could not be repaired.");
      }
      const data: ReplanResult = await response.json();
      setPlan(data.plan);
      setChanges(data.changes);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Something went wrong.");
    } finally {
      setWorking(false);
    }
  }

  if (loading) {
    return (
      <main className="centered">
        <div className="loader" />
        <p>Loading the sample semester…</p>
      </main>
    );
  }

  if (!scenario) {
    return (
      <main className="centered">
        <p className="eyebrow">DueAhead</p>
        <h1>The sample could not be loaded.</h1>
        <p>{error}</p>
      </main>
    );
  }

  const todaySessions = plan?.sessions.filter(
    (session) => session.day === plan.today,
  );
  const firstInfeasible = plan?.weekly_risks.find(
    (risk) => risk.state === "infeasible",
  );
  const meaningfulChanges = changes.filter((change) => change.kind !== "kept");

  return (
    <main>
      <header className="site-header">
        <a className="brand" href="#">
          <span className="brand-mark">D</span>
          DueAhead
        </a>
        <p>Your deadlines don&apos;t move. Your plan should.</p>
        <span className="demo-pill">Sample scenario</span>
      </header>

      <section className="hero">
        <div>
          <p className="eyebrow">Academic feasibility, not wishful planning</p>
          <h1>Know what fits before the week falls apart.</h1>
          <p className="hero-copy">
            Verify the facts, set your real capacity, and see the first deadline
            your current plan cannot meet.
          </p>
        </div>
        <div className="step-track" aria-label="Progress">
          {["Verify", "Capacity", "Plan & recover"].map((label, index) => {
            const activeIndex = phase === "verify" ? 0 : phase === "capacity" ? 1 : 2;
            return (
              <div className={index <= activeIndex ? "step active" : "step"} key={label}>
                <span>{index + 1}</span>
                {label}
              </div>
            );
          })}
        </div>
      </section>

      {error && <div className="error-banner">{error}</div>}

      {phase === "verify" && (
        <section className="workspace">
          <div className="section-heading">
            <div>
              <p className="eyebrow">Step 1 · Verify the source</p>
              <h2>Nothing enters the planner until you confirm it.</h2>
            </div>
            <div className="source-chip">
              <span>PDF</span>
              <div>
                <strong>{scenario.source_document.name}</strong>
                <small>{scenario.source_document.page_count} pages · synthetic demo</small>
              </div>
            </div>
          </div>

          <div className="assessment-grid">
            {scenario.assessment_drafts.map((draft) => (
              <article className="assessment-card" key={draft.id}>
                <div className="course-line">
                  <span>{draft.course_code}</span>
                  <small>
                    {draft.proposals.filter((item) => verified.has(item.id)).length}/
                    {draft.proposals.length} confirmed
                  </small>
                </div>
                <h3>{draft.title}</h3>
                <div className="proposal-list">
                  {draft.proposals.map((proposal) => (
                    <label className="proposal" key={proposal.id}>
                      <input
                        type="checkbox"
                        checked={verified.has(proposal.id)}
                        onChange={() => toggleVerified(proposal.id)}
                      />
                      <span className="custom-check" aria-hidden="true">✓</span>
                      <span className="proposal-content">
                        <span className="proposal-value">
                          <small>{fieldLabels[proposal.field_name]}</small>
                          <strong>{displayValue(proposal)}</strong>
                        </span>
                        <span className="source-quote">
                          “{proposal.source_text}”
                          <small>
                            Page {proposal.source_page} · {Math.round(proposal.confidence * 100)}%
                            confidence
                          </small>
                        </span>
                      </span>
                    </label>
                  ))}
                </div>
              </article>
            ))}
          </div>

          <div className="action-bar">
            <button
              className="secondary-button"
              onClick={() => setVerified(new Set(allProposalIds))}
            >
              Confirm all sample fields
            </button>
            <button
              className="primary-button"
              disabled={!allVerified}
              onClick={() => setPhase("capacity")}
            >
              Set my capacity <span>→</span>
            </button>
          </div>
        </section>
      )}

      {phase === "capacity" && (
        <section className="workspace">
          <div className="section-heading">
            <div>
              <p className="eyebrow">Step 2 · Capacity, not aspiration</p>
              <h2>How much focused time actually exists?</h2>
              <p>Protected days remain empty. The safety reserve absorbs normal disruption.</p>
            </div>
            <label className="buffer-control">
              <span>Safety reserve</span>
              <strong>{buffer}%</strong>
              <input
                type="range"
                min="0"
                max="30"
                step="5"
                value={buffer}
                onChange={(event) => setBuffer(Number(event.target.value))}
              />
            </label>
          </div>

          <div className="capacity-grid">
            {capacities.slice(0, 14).map((capacity, index) => (
              <article
                className={`capacity-card ${capacity.protected ? "protected" : ""}`}
                key={capacity.day}
              >
                <div>
                  <small>{formatDate(capacity.day, { weekday: "short" })}</small>
                  <strong>{formatDate(capacity.day)}</strong>
                </div>
                <label>
                  <input
                    aria-label={`Hours available on ${capacity.day}`}
                    type="number"
                    min="0"
                    max="12"
                    step="0.5"
                    disabled={capacity.protected}
                    value={capacity.raw_minutes / 60}
                    onChange={(event) =>
                      updateCapacity(index, {
                        raw_minutes: Math.round(Number(event.target.value) * 60),
                      })
                    }
                  />
                  <span>hours</span>
                </label>
                <button
                  className={capacity.protected ? "rest-toggle active" : "rest-toggle"}
                  onClick={() =>
                    updateCapacity(index, { protected: !capacity.protected })
                  }
                >
                  {capacity.protected ? "Protected rest" : "Protect day"}
                </button>
              </article>
            ))}
          </div>

          <div className="action-bar">
            <button className="secondary-button" onClick={() => setPhase("verify")}>
              ← Review sources
            </button>
            <button className="primary-button" disabled={working} onClick={generatePlan}>
              {working ? "Calculating…" : "Run reality check"} <span>→</span>
            </button>
          </div>
        </section>
      )}

      {phase === "plan" && plan && (
        <section className="workspace dashboard">
          <div className="reality-card">
            <div>
              <p className="eyebrow">Reality check</p>
              <RiskBadge state={firstInfeasible ? "infeasible" : "on_track"} />
              <h2>
                {firstInfeasible
                  ? `You are ${formatMinutes(firstInfeasible.deficit_minutes)} short.`
                  : "Your verified work fits."}
              </h2>
              <p>
                {firstInfeasible
                  ? `By ${formatDate(firstInfeasible.week_end)}, required work exceeds usable capacity after your ${buffer}% safety reserve.`
                  : "The current plan fits without spending the safety reserve."}
              </p>
            </div>
            <div className="ledger-number">
              <span>Unallocated</span>
              <strong>
                {formatMinutes(
                  plan.unallocated_work.reduce((sum, item) => sum + item.minutes, 0),
                )}
              </strong>
              <small>honestly left outside the plan</small>
            </div>
          </div>

          {meaningfulChanges.length > 0 && (
            <div className="change-banner" data-testid="replan-changes">
              <div>
                <p className="eyebrow">Stable recovery</p>
                <strong>
                  {changes.filter((change) => change.kind === "kept").length} sessions stayed
                  exactly where they were.
                </strong>
              </div>
              <ul>
                {meaningfulChanges.map((change, index) => (
                  <li key={`${change.kind}-${change.session_id ?? index}`}>
                    <span>{change.kind}</span>
                    {formatMinutes(change.minutes)} · {change.reason}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="dashboard-grid">
            <section className="panel today-panel">
              <div className="panel-heading">
                <div>
                  <p className="eyebrow">Today · {formatDate(plan.today)}</p>
                  <h2>Your next concrete actions</h2>
                </div>
                <span className="count-pill">{todaySessions?.length ?? 0} sessions</span>
              </div>
              {todaySessions?.length ? (
                <div className="session-list">
                  {todaySessions.map((session, index) => (
                    <article className="session-card" key={session.id}>
                      <div className="session-index">{String(index + 1).padStart(2, "0")}</div>
                      <div className="session-body">
                        <div className="session-title">
                          <span>{session.course_code}</span>
                          <strong>{session.title}</strong>
                          <time>{formatMinutes(session.planned_minutes)}</time>
                        </div>
                        <ExplanationPanel session={session} />
                      </div>
                      <button
                        className="missed-button"
                        disabled={working || changes.length > 0}
                        onClick={() => markMissed(session.id)}
                      >
                        Mark missed
                      </button>
                    </article>
                  ))}
                </div>
              ) : (
                <div className="empty-state">
                  <strong>No work remains on today&apos;s plan.</strong>
                  <p>Recovery starts from the next available day.</p>
                </div>
              )}
            </section>

            <aside className="panel unallocated-panel">
              <p className="eyebrow">Does not fit</p>
              <h2>Work requiring a trade-off</h2>
              {plan.unallocated_work.map((item) => (
                <article key={item.assessment_id}>
                  <div>
                    <span>{item.course_code}</span>
                    <strong>{item.title}</strong>
                  </div>
                  <b>{formatMinutes(item.minutes)}</b>
                  <p>{item.reason}</p>
                </article>
              ))}
            </aside>
          </div>

          <section className="forecast-section">
            <div className="section-heading compact">
              <div>
                <p className="eyebrow">Four-week forecast</p>
                <h2>The feasibility ledger</h2>
              </div>
              <button className="text-button" onClick={() => setPhase("capacity")}>
                Adjust capacity
              </button>
            </div>
            <div className="forecast-grid">
              {plan.weekly_risks.map((risk, index) => (
                <article className={`forecast-card ${risk.state}`} key={risk.week_start}>
                  <div className="forecast-top">
                    <span>Week {index + 1}</span>
                    <RiskBadge state={risk.state} />
                  </div>
                  <h3>
                    {formatDate(risk.week_start)} — {formatDate(risk.week_end)}
                  </h3>
                  <div className="meter">
                    <span
                      style={{ width: `${Math.min(100, risk.utilization_percent)}%` }}
                    />
                  </div>
                  <dl>
                    <div>
                      <dt>Planned</dt>
                      <dd>{formatMinutes(risk.allocated_minutes)}</dd>
                    </div>
                    <div>
                      <dt>Usable</dt>
                      <dd>{formatMinutes(risk.usable_capacity_minutes)}</dd>
                    </div>
                    <div>
                      <dt>Reserve</dt>
                      <dd>{formatMinutes(risk.reserved_minutes)}</dd>
                    </div>
                    <div>
                      <dt>Deficit</dt>
                      <dd>{formatMinutes(risk.deficit_minutes)}</dd>
                    </div>
                  </dl>
                </article>
              ))}
            </div>
          </section>
        </section>
      )}

      <footer>
        <span>DueAhead</span>
        <p>Deterministic planning. Verified inputs. Honest trade-offs.</p>
      </footer>
    </main>
  );
}
