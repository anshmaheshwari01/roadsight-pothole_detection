import { Link } from "react-router-dom";
import { SITE } from "../config.js";
import { usePageTitle } from "../lib/usePageTitle.js";

const Contact = () => <a href={`mailto:${SITE.contactEmail}`}>{SITE.contactEmail}</a>;

export function Privacy() {
  usePageTitle("Privacy policy");
  return (
    <div className="container page">
      <div className="prose">
        <h1>Privacy policy</h1>
        <p className="muted">Last updated {SITE.legalUpdated}</p>

        <h2>Who runs this service</h2>
        <p>
          {SITE.operator} runs {SITE.name} at {SITE.domain}. For any question about your data, write to <Contact />.
        </p>

        <h2>What we collect and why</h2>
        <ul>
          <li>
            <strong>Account.</strong> Your email address, an optional name, and your password stored only as a salted hash, which
            cannot be turned back into the password. We also keep when the account was made and when you last signed in. We use
            this to let you sign in and to show you your own reports.
          </li>
          <li>
            <strong>Reports.</strong> When you turn on &quot;Save reports&quot; in the live camera, we store for each new pothole
            the picture, the boxes, the severity score, the time, and your GPS position if your phone sends it. A report is linked
            to your account. We use reports to show you and the administrators where potholes are.
          </li>
          <li>
            <strong>Photos and videos you check.</strong> A photo you check is processed and not stored. A video is processed and
            deleted as soon as the check is finished. Nothing from a check is kept unless you ask to share it.
          </li>
          <li>
            <strong>Photos you share.</strong> If you tick the share box, we store the photo, the boxes the model found, the
            conditions you chose, and a link to your account. The photo is saved again before it is stored, so the camera and
            location details inside the file are not kept. For a video, we store up to 10 still frames that show potholes, in the
            same way. Only administrators can see shared photos. An administrator either adds a photo to a dataset used to test
            and train the detection model, or deletes it. A photo that is added is stored under a number and not under your name.
            The link to your account stays in our database so that we can remove the photo if you ask.
          </li>
          <li>
            <strong>Live camera pictures.</strong> Pictures from the live camera are sent to our server for detection. The latest
            picture of your session stays in the server&apos;s memory so the live view can show it. It is not saved unless
            &quot;Save reports&quot; is on.
          </li>
          <li>
            <strong>Security records.</strong> We record sign-ins, failed sign-in attempts (with the email that was typed),
            sign-ups and administrator actions, together with the IP address. We use them to keep the service secure and to slow
            down repeated password guessing.
          </li>
        </ul>

        <h2>Cookies and browser storage</h2>
        <p>
          We do not use cookies, advertising or analytics. After you sign in, your browser keeps a sign-in token in its local
          storage until you sign out or it expires (12 hours for users, 4 hours for administrators).
        </p>

        <h2>Other services that receive some data</h2>
        <ul>
          <li>The map loads its tiles from OpenStreetMap, which therefore receives your IP address and the map area you view.</li>
          <li>
            The network and hosting services that deliver this website to you handle the traffic between your device and our
            server.
          </li>
        </ul>

        <h2>Who can see your data</h2>
        <p>
          You can see your own reports. Administrators can see all reports, the list of users, shared photos and the security
          records. We do not sell personal data and we do not share it with advertisers.
        </p>

        <h2>How long we keep it</h2>
        <p>
          There is no automatic deletion yet. We keep your account and reports until you ask us to delete them or the service
          ends. Photos that an administrator rejects are deleted at once. We delete data when you ask, as described below.
        </p>

        <h2>Your choices</h2>
        <p>
          You can ask us to show you the data we hold about you, to correct it, to delete your account and reports, or to remove a
          photo you shared. Write to <Contact />. Depending on where you live, data protection law may give you further rights.
          If a photo has already been used to train a model, we can remove the photo from the dataset but we cannot undo the
          training.
        </p>

        <h2>Security</h2>
        <p>
          Passwords are stored as hashes, access to data is limited by account type, and picture links expire. No system is
          perfectly secure, so please use a password you do not use anywhere else.
        </p>

        <h2>Children</h2>
        <p>This service is not meant for children.</p>

        <h2>Changes</h2>
        <p>
          If we change this policy we will change the date at the top. Our <Link to="/terms">terms and conditions</Link> also apply.
        </p>
      </div>
    </div>
  );
}

export function Terms() {
  usePageTitle("Terms and conditions");
  return (
    <div className="container page">
      <div className="prose">
        <h1>Terms and conditions</h1>
        <p className="muted">Last updated {SITE.legalUpdated}</p>

        <h2>The service</h2>
        <p>
          {SITE.name} lets you check photos, videos and live camera pictures for potholes, save reports, and see them on a map.
          It is run by {SITE.operator}. By creating an account or using the service you agree to these terms.
        </p>

        <h2>Your account</h2>
        <ul>
          <li>Give a real email address and keep your password to yourself.</li>
          <li>You are responsible for what is done with your account.</li>
          <li>We may suspend an account that is misused. You can ask us to delete your account at any time.</li>
        </ul>

        <h2>Acceptable use</h2>
        <ul>
          <li>Do not upload anything illegal, or anything you have no right to upload.</li>
          <li>Do not upload pictures whose main subject is a person. Pictures of roads are what the service is for.</li>
          <li>Do not try to break into the service, overload it, or collect data from it in bulk.</li>
          <li>
            Do not use the service while driving. Mount the phone before you start, and follow the traffic laws where you are.
          </li>
        </ul>

        <h2>Results are estimates</h2>
        <p>
          The detector misses some potholes and marks some things that are not potholes. Severity scores are approximate.
          The service is not a safety system and does not replace an inspection by the road authority. Do not rely on it for
          decisions where a mistake could hurt someone.
        </p>

        <h2>Photos you share</h2>
        <p>
          You keep ownership of your photos. When you tick the share box, you allow us to store the photo, to have administrators
          review it and correct its boxes, and to use it to test, train and improve detection models and to describe the results
          in reports and papers. We will not publish a photo that shows an identifiable person or a number plate. You can ask us
          to remove a shared photo, as explained in the <Link to="/privacy">privacy policy</Link>.
        </p>

        <h2>Availability</h2>
        <p>
          The service is provided as it is. It may be unavailable, change, or stop. There are limits on how many photos and videos
          you can check per hour.
        </p>

        <h2>Liability</h2>
        <p>
          As far as the law allows, we are not responsible for loss that comes from using the service, from not being able to use
          it, or from a wrong or missing detection. Nothing in these terms limits a right that the law says cannot be limited.
        </p>

        <h2>Law</h2>
        <p>These terms are governed by the law of {SITE.jurisdiction}.</p>

        <h2>Changes and contact</h2>
        <p>
          If we change these terms we will change the date at the top. Questions go to <Contact />.
        </p>
      </div>
    </div>
  );
}
