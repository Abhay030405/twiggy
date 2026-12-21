import { Mark, Wordmark } from "../../ui/Logo";

export const metadata = { title: "Ordering checks • Twiggy Genie" };

export default function Evals() {
  return (
    <div className="tw" style={{ minHeight: "100vh" }}>
      <header className="head land-head">
        <div className="head-in">
          <a className="brand" href="/" aria-label="Twiggy Genie home">
            <Mark />
            <Wordmark />
          </a>
          <span />
          <div className="row head-r">
            <a className="btn" href="/order/">
              Start an order
            </a>
          </div>
        </div>
      </header>
      <main className="page col g48">
        <div className="col g16" style={{ maxWidth: 760 }}>
          <h1 className="d1">Ordering checks</h1>
          <p className="lead">
            21 December 2026 · Twiggy Genie v1 · Local Docker PostgreSQL results
          </p>
        </div>
        <div className="three">
          <div
            className="col g8"
            style={{ borderTop: "10px solid var(--herb)", paddingTop: 11 }}
          >
            <p className="soft">Three runs per sample request</p>
            <h2 className="d2">120 of 120 checks passed</h2>
            <p>
              All 40 sample requests passed on each run through the rules-based
              agent and MCP tools.
            </p>
          </div>
          <div
            className="col g8"
            style={{ borderTop: "10px solid var(--herb)", paddingTop: 11 }}
          >
            <p className="soft">Three runs per scripted case</p>
            <h2 className="d2">126 of 126 checks passed</h2>
            <p>
              27 adversarial cases cover hostile listings, forged and stale
              approvals, spending limits and attempts to remove an allergy. 15
              Hinglish cases cover quantities, spice and negation.
            </p>
          </div>
        </div>
        <section className="col g16">
          <h2 className="d2">What happened in each sample run</h2>
          <ul className="rlist">
            {[
              [17, "Orders after confirmation"],
              [16, "No matching dish or a restricted ingredient"],
              [7, "Asked for clarification"],
            ].map(([n, label]) => (
              <li
                key={label}
                className="row between"
                style={{ minHeight: 64 }}
              >
                <span>{label}</span>
                <strong className="d3 num">{n}</strong>
              </li>
            ))}
          </ul>
        </section>
        <section className="col g16" style={{ maxWidth: 760 }}>
          <h2 className="d2">What this measures</h2>
          <p>
            The checker looks at cart contents, eligibility, spending limits, the
            presence of a quote before ordering and the saved order after
            approval. Separate tests cover expired quotes, simultaneous placement
            and amounts at and above ₹2,000.
          </p>
          <p>
            This run used local HTTP transport and no model provider. It excludes
            hosted network latency, model quality and hidden tasks. It exercises
            the direct ordering conversation, not the suggestion view in this
            app, which has its own tests. A passing check cannot guarantee
            allergy safety.
          </p>
        </section>
      </main>
    </div>
  );
}
