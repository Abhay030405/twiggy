export default function Evals() {
  return (
    <div className="report">
      <a href="/">← Back to Twiggy</a>
      <h1>Ordering checks</h1>
      <p>21 December 2026 · Twiggy Genie v1 · Historical local simulator results</p>
      <div className="dish">
        <small>Three runs per sample request</small>
        <h2>120 of 120 checks passed</h2>
        <p>
          All 40 sample requests passed on each run through the rules-based
          agent and MCP tools before the switch to Docker PostgreSQL. A new database run is pending.
        </p>
      </div>
      <h2>What happened in each run</h2>
      {[
        [17, "Orders after confirmation"],
        [16, "No matching dish or a restricted ingredient"],
        [7, "Asked for clarification"],
      ].map(([n, label]) => (
        <div className="line item" key={label}>
          <span>{label}</span>
          <strong>{n}</strong>
        </div>
      ))}
      <h2>What this measures</h2>
      <p>
        The checker looks at cart contents, eligibility, spending limits, the
        presence of a quote before ordering and the saved order after approval.
        Separate tests cover expired quotes, simultaneous placement and amounts
        at and above ₹2,000.
      </p>
      <p>
        This run used local HTTP transport and no model provider. It excludes
        hosted network latency, model quality and hidden tasks. A passing check
        cannot guarantee allergy safety.
      </p>
    </div>
  );
}
