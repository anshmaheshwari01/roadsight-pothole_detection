import { useState } from "react";

// A password field with a Show / Hide button. Keeps the same id and value handling as a plain input.
export function PasswordInput({ id, value, onChange, autoComplete, required = false }) {
  const [shown, setShown] = useState(false);
  return (
    <div className="password-wrap">
      <input
        id={id}
        type={shown ? "text" : "password"}
        autoComplete={autoComplete}
        required={required}
        value={value}
        onChange={onChange}
      />
      <button
        type="button"
        className="btn btn-quiet btn-small password-toggle"
        aria-pressed={shown}
        aria-controls={id}
        onClick={() => setShown((s) => !s)}
      >
        {shown ? "Hide" : "Show"}
      </button>
    </div>
  );
}

// A question that opens to show its answer. Native <details> is used so it works without JavaScript.
export function Faq({ items }) {
  return (
    <div className="faq">
      {items.map((item) => (
        <details key={item.q}>
          <summary>{item.q}</summary>
          <p>{item.a}</p>
        </details>
      ))}
    </div>
  );
}
