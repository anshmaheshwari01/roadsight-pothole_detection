import { Link } from "react-router-dom";
import { usePageTitle } from "../lib/usePageTitle.js";

export default function NotFound() {
  usePageTitle("Page not found");
  return (
    <div className="container page">
      <h1>Page not found</h1>
      <p>This address does not exist. Go back to the <Link to="/">home page</Link>.</p>
    </div>
  );
}
