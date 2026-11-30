import { useEffect } from "react";
import { Link, useLocation } from "react-router-dom";
import { Faq } from "../components/Forms.jsx";
import { useAuth } from "../lib/auth.jsx";
import { usePageTitle } from "../lib/usePageTitle.js";

// Line icons, 24 by 24, one stroke weight. Shapes follow the Lucide set.
const ICONS = {
  photo: (
    <>
      <rect x="3" y="5" width="18" height="14" rx="2" />
      <circle cx="9" cy="11" r="2" />
      <path d="m21 16-4.5-4.5L8 19" />
    </>
  ),
  camera: (
    <>
      <path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2.5-3Z" />
      <circle cx="12" cy="13" r="3" />
    </>
  ),
  map: (
    <>
      <path d="M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2Z" />
      <path d="M9 4v14" />
      <path d="M15 6v14" />
    </>
  ),
  shield: (
    <>
      <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z" />
      <path d="m9 12 2 2 4-4" />
    </>
  ),
};

function Icon({ name }) {
  return (
    <span className="card-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24">{ICONS[name]}</svg>
    </span>
  );
}

const reveal = (ms) => ({ "data-reveal": "", style: { "--rd": `${ms}ms` } });

export default function Home() {
  usePageTitle("");
  const { user } = useAuth();
  const { hash } = useLocation();
  useEffect(() => {
    if (hash) {
      const el = document.getElementById(hash.slice(1));
      if (el) el.scrollIntoView();
    }
  }, [hash]);

  return (
    <>
      <section className="hero">
        <div className="container hero-grid">
          <div>
            <span className="eyebrow" {...reveal(0)}>
              Road damage, mapped
            </span>
            <h1 {...reveal(60)}>
              Find potholes in photos, videos and <em>live camera feeds.</em>
            </h1>
            <p className="lead" {...reveal(180)}>
              RoadSight Pothole Detection draws a box around each pothole it finds, scores how severe it looks, and saves a report with the
              picture and the GPS position, so that someone can review it and get it repaired.
            </p>
            <div className="btn-row" {...reveal(300)}>
              {user ? (
                <Link className="btn" to="/app">
                  Open the app
                </Link>
              ) : (
                <>
                  <Link className="btn" to="/register">
                    Create an account
                  </Link>
                  <Link className="btn btn-secondary" to="/login">
                    Sign in
                  </Link>
                </>
              )}
            </div>
          </div>
          <aside className="report-card" aria-label="What a report contains" {...reveal(420)}>
            <div className="rc-head">
              <h2>What a report contains</h2>
              <span className="rc-live" aria-hidden="true">
                <span className="rc-dot" />
                Report
              </span>
            </div>
            <ul>
              <li>The original photo, the same photo with boxes, and a heatmap of the detections.</li>
              <li>The GPS position, when the phone shares it.</li>
              <li>A severity score and a low, medium or high tier.</li>
              <li>A status that moves from detected to verified, assigned and repaired.</li>
            </ul>
            <div className="route" aria-hidden="true">
              <div className="route-label">The route a report takes</div>
              <ol>
                <li className="done">Detected</li>
                <li className="leg" />
                <li>Verified</li>
                <li className="leg" />
                <li>Assigned</li>
                <li className="leg" />
                <li>Repaired</li>
              </ol>
            </div>
          </aside>
        </div>
      </section>

      <section className="section container" aria-labelledby="what">
        <div className="section-head">
          <span className="eyebrow" {...reveal(0)}>
            Four ways to use it
          </span>
          <h2 id="what" {...reveal(80)}>
            What you can do
          </h2>
        </div>
        <div className="features">
          <div {...reveal(0)}>
            <Icon name="photo" />
            <h3>Check a photo or a video</h3>
            <p>
              Upload a picture or a clip from a dash camera. You get the boxes, a severity score and a heatmap. A video is checked
              about four times a second, and each pothole is counted once.
            </p>
          </div>
          <div {...reveal(90)}>
            <Icon name="camera" />
            <h3>Use the live camera</h3>
            <p>
              Mount a phone on the dashboard and open the live camera. It shows boxes as potholes are found and can save a report
              for each new pothole, with the GPS position.
            </p>
          </div>
          <div {...reveal(180)}>
            <Icon name="map" />
            <h3>Review reports on a map</h3>
            <p>
              Saved reports appear in a list and on a map. Nearby reports are grouped when you zoom out, and an optional layer
              shows where reports are concentrated.
            </p>
          </div>
          <div {...reveal(270)}>
            <Icon name="shield" />
            <h3>Help improve the detector</h3>
            <p>
              You can choose to share a photo. Administrators review shared photos, correct the boxes, and add them to a dataset
              used to test and train the model. Sharing is off unless you tick the box.
            </p>
          </div>
        </div>
      </section>

      <section className="section container" id="how" aria-labelledby="how-title">
        <div className="section-head">
          <span className="eyebrow" {...reveal(0)}>
            Four steps
          </span>
          <h2 id="how-title" {...reveal(80)}>
            How to use it
          </h2>
        </div>
        <ol className="steps">
          <li {...reveal(0)}>
            <h3>Create an account</h3>
            <p>Use an email address and a password of at least 8 characters.</p>
          </li>
          <li {...reveal(90)}>
            <h3>Check a picture or start the camera</h3>
            <p>
              Open &quot;Check a photo or video&quot; and choose a file, or open &quot;Live camera&quot; on a phone that is mounted
              and not held while driving.
            </p>
          </li>
          <li {...reveal(180)}>
            <h3>Look at the result</h3>
            <p>Each pothole has a box, a confidence value and a severity score. Change the heatmap colours if that helps you read it.</p>
          </li>
          <li {...reveal(270)}>
            <h3>Find your reports later</h3>
            <p>Saved reports are under Reports and Map. Administrators can change a report&apos;s status as the repair progresses.</p>
          </li>
        </ol>
      </section>

      <section className="section container" aria-labelledby="score">
        <div className="two-info">
          <div className="panel" {...reveal(0)}>
            <h2 id="score">How severity is scored</h2>
            <div className="prose">
              <p>The score combines four inputs, each between 0 and 1, with these weights:</p>
              <div className="weights" aria-hidden="true">
                <div className="weight-row"><span>Detector confidence</span><div className="bartrack"><div className="barfill" style={{ width: "40%" }} /></div><b>40%</b></div>
                <div className="weight-row"><span>Size in the picture</span><div className="bartrack"><div className="barfill" style={{ width: "30%" }} /></div><b>30%</b></div>
                <div className="weight-row"><span>Nearby open reports</span><div className="bartrack"><div className="barfill" style={{ width: "20%" }} /></div><b>20%</b></div>
                <div className="weight-row"><span>Road importance</span><div className="bartrack"><div className="barfill" style={{ width: "10%" }} /></div><b>10%</b></div>
              </div>
              <ul>
                <li>Detector confidence, 40 percent.</li>
                <li>How large the pothole looks in the picture, 30 percent.</li>
                <li>How many open reports are within 25 metres, when a GPS position is available, 20 percent.</li>
                <li>A road importance setting, 10 percent. It is a fixed value for now.</li>
              </ul>
              <p>
                Low, medium and high are cut-offs on this score. They are provisional. A single photo does not say how far away the
                pothole was, so a pothole seen from far away looks smaller and can score lower than the same pothole up close. That
                is a known limit of this version.
              </p>
            </div>
          </div>
          <div className="panel" aria-labelledby="limits" {...reveal(120)}>
            <h2 id="limits">What it cannot do yet</h2>
            <div className="prose">
              <ul>
                <li>It does not measure depth in centimetres.</li>
                <li>It misses some potholes, more often when they are small, far away, in the dark, or in fog.</li>
                <li>It can mark things that are not potholes, such as shadows or road patches. Treat each detection as something to check.</li>
                <li>It is not a safety system. Do not use it while driving.</li>
              </ul>
            </div>
            <h2 id="data" style={{ marginTop: 28 }}>
              Your data
            </h2>
            <div className="prose">
              <p>
                Photos you only check are not stored. A video is deleted as soon as it has been checked. A photo is stored only if
                you ask to share it, and then only administrators can see it. Read the <Link to="/privacy">privacy policy</Link> for
                the details.
              </p>
            </div>
          </div>
        </div>
      </section>

      <section className="section container" aria-labelledby="faq">
        <div className="section-head">
          <span className="eyebrow" {...reveal(0)}>
            Questions
          </span>
          <h2 id="faq" {...reveal(80)}>
            Common questions
          </h2>
        </div>
        <div className="panel faq-panel" {...reveal(160)}>
          <Faq
            items={[
              {
                q: "What does RoadSight Pothole Detection do?",
                a: "RoadSight Pothole Detection finds potholes in photos, videos and live camera feeds. It draws a box around each pothole, scores its severity and saves a report with the GPS position.",
              },
              {
                q: "Where is RoadSight Pothole Detection located?",
                a: "RoadSight Pothole Detection is a college project from India, made by Ansh Maheshwari and Agraj Pachauri.",
              },
              {
                q: "Who is RoadSight Pothole Detection for?",
                a: "RoadSight Pothole Detection is for people who report road damage, such as road teams, students and citizens in India. Users aged 15 and above can create an account.",
              },
              {
                q: "How do I contact RoadSight Pothole Detection?",
                a: "Use the contact page on this site, or email anshmaheshwari0112@gmail.com.",
              },
            ]}
          />
        </div>
      </section>

      {!user ? (
        <section className="container">
          <div className="cta">
            <span className="eyebrow" {...reveal(60)}>
              Ready when you are
            </span>
            <h2 {...reveal(140)}>Try it on your own photos</h2>
            <p {...reveal(220)}>Creating an account takes a minute.</p>
            <div className="btn-row" {...reveal(300)}>
              <Link className="btn" to="/register">
                Create an account
              </Link>
              <Link className="btn btn-secondary" to="/login">
                Sign in
              </Link>
            </div>
          </div>
        </section>
      ) : null}
    </>
  );
}
