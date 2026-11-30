import { useEffect } from "react";
import { Link, useLocation } from "react-router-dom";
import { Faq } from "../components/Forms.jsx";
import { useAuth } from "../lib/auth.jsx";
import { usePageTitle } from "../lib/usePageTitle.js";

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
            <h1>Find potholes in photos, videos and live camera feeds.</h1>
            <p className="lead">
              RoadSight Pothole Detection draws a box around each pothole it finds, scores how severe it looks, and saves a report with the
              picture and the GPS position, so that someone can review it and get it repaired.
            </p>
            <div className="btn-row">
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
          <aside className="report-card" aria-label="What a report contains">
            <div className="rc-head">
              <h2>What a report contains</h2>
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
        <h2 id="what">What you can do</h2>
        <div className="features">
          <div>
            <h3>Check a photo or a video</h3>
            <p>
              Upload a picture or a clip from a dash camera. You get the boxes, a severity score and a heatmap. A video is checked
              about four times a second, and each pothole is counted once.
            </p>
          </div>
          <div>
            <h3>Use the live camera</h3>
            <p>
              Mount a phone on the dashboard and open the live camera. It shows boxes as potholes are found and can save a report
              for each new pothole, with the GPS position.
            </p>
          </div>
          <div>
            <h3>Review reports on a map</h3>
            <p>
              Saved reports appear in a list and on a map. Nearby reports are grouped when you zoom out, and an optional layer
              shows where reports are concentrated.
            </p>
          </div>
          <div>
            <h3>Help improve the detector</h3>
            <p>
              You can choose to share a photo. Administrators review shared photos, correct the boxes, and add them to a dataset
              used to test and train the model. Sharing is off unless you tick the box.
            </p>
          </div>
        </div>
      </section>

      <section className="section container" id="how" aria-labelledby="how-title">
        <h2 id="how-title">How to use it</h2>
        <ol className="steps">
          <li>
            <h3>Create an account</h3>
            <p>Use an email address and a password of at least 8 characters.</p>
          </li>
          <li>
            <h3>Check a picture or start the camera</h3>
            <p>
              Open &quot;Check a photo or video&quot; and choose a file, or open &quot;Live camera&quot; on a phone that is mounted
              and not held while driving.
            </p>
          </li>
          <li>
            <h3>Look at the result</h3>
            <p>Each pothole has a box, a confidence value and a severity score. Change the heatmap colours if that helps you read it.</p>
          </li>
          <li>
            <h3>Find your reports later</h3>
            <p>Saved reports are under Reports and Map. Administrators can change a report&apos;s status as the repair progresses.</p>
          </li>
        </ol>
      </section>

      <section className="section container" aria-labelledby="score">
        <h2 id="score">How severity is scored</h2>
        <div className="prose">
          <p>The score combines four inputs, each between 0 and 1, with these weights:</p>
          <ul>
            <li>Detector confidence, 40 percent.</li>
            <li>How large the pothole looks in the picture, 30 percent.</li>
            <li>How many open reports are within 25 metres, when a GPS position is available, 20 percent.</li>
            <li>A road importance setting, 10 percent. It is a fixed value for now.</li>
          </ul>
          <p>
            Low, medium and high are cut-offs on this score. They are provisional. A single photo does not say how far away the
            pothole was, so a pothole seen from far away looks smaller and can score lower than the same pothole up close. That is
            a known limit of this version.
          </p>
        </div>
      </section>

      <section className="section container" aria-labelledby="limits">
        <h2 id="limits">What it cannot do yet</h2>
        <div className="prose">
          <ul>
            <li>It does not measure depth in centimetres.</li>
            <li>It misses some potholes, more often when they are small, far away, in the dark, or in fog.</li>
            <li>It can mark things that are not potholes, such as shadows or road patches. Treat each detection as something to check.</li>
            <li>It is not a safety system. Do not use it while driving.</li>
          </ul>
        </div>
      </section>

      <section className="section container" aria-labelledby="data">
        <h2 id="data">Your data</h2>
        <div className="prose">
          <p>
            Photos you only check are not stored. A video is deleted as soon as it has been checked. A photo is stored only if you
            ask to share it, and then only administrators can see it. Read the <Link to="/privacy">privacy policy</Link> for the
            details.
          </p>
        </div>
      </section>

      <section className="section container" aria-labelledby="faq">
        <h2 id="faq">Common questions</h2>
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
      </section>

      {!user ? (
        <section className="container">
          <div className="cta">
            <h2>Try it on your own photos</h2>
            <p>Creating an account takes a minute.</p>
            <Link className="btn" to="/register">
              Create an account
            </Link>
          </div>
        </section>
      ) : null}
    </>
  );
}
