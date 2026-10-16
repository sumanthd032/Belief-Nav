import { useState, type FormEvent } from "react";
import { api, ApiError } from "../api/client";

export function SignIn({
  onSignedIn,
}: {
  onSignedIn: (token: string) => Promise<void>;
}) {
  const [user, setUser] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const r = await api.login(user.trim(), password);
      await onSignedIn(r.token);
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Could not reach the server",
      );
    }
  }

  return (
    <form className="signin" onSubmit={submit} aria-label="Sign in">
      <img src="./logo-lockup.svg" alt="BeliefNav" />
      <h1>Map Studio</h1>
      <label>
        User name
        <br />
        <input
          value={user}
          onChange={(e) => setUser(e.target.value)}
          autoComplete="username"
        />
      </label>
      <label>
        Password
        <br />
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="current-password"
        />
      </label>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <button className="primary" type="submit" disabled={!user || !password}>
        Sign in
      </button>
    </form>
  );
}

export function ChangePassword({
  onChanged,
}: {
  onChanged: () => Promise<void>;
}) {
  const [old, setOld] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (next !== again) {
      setError("The two new passwords differ");
      return;
    }
    try {
      await api.changePassword(old, next);
      await onChanged();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Could not reach the server",
      );
    }
  }

  return (
    <form
      className="signin"
      onSubmit={submit}
      aria-label="Choose a new password"
    >
      <h1>Choose your password</h1>
      <p className="muted">
        Replace the one-time password with your own, 10 characters or more.
      </p>
      <label>
        One-time password
        <br />
        <input
          type="password"
          value={old}
          onChange={(e) => setOld(e.target.value)}
        />
      </label>
      <label>
        New password
        <br />
        <input
          type="password"
          value={next}
          onChange={(e) => setNext(e.target.value)}
        />
      </label>
      <label>
        New password again
        <br />
        <input
          type="password"
          value={again}
          onChange={(e) => setAgain(e.target.value)}
        />
      </label>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <button className="primary" type="submit">
        Save password
      </button>
    </form>
  );
}
