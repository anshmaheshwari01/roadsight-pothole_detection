import { Component } from "react";

// If a page crashes, show a plain message instead of a blank screen.
export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { failed: false };
  }
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch(error) {
    console.error("RoadSight page error:", error);
  }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className="container page">
        <h1>Something went wrong</h1>
        <p>The page could not be shown. Reload the page. If it keeps happening, write to the people who run the service.</p>
        <button type="button" className="btn" onClick={() => window.location.reload()}>
          Reload the page
        </button>
      </div>
    );
  }
}
