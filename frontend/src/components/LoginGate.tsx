import React, { useState } from 'react'

export default function LoginGate({ onDone, error }: {
  onDone: (code: string) => void, error: string
}) {
  const [value, setValue] = useState('')

  function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault()
    onDone(value.trim())
  }

  return (
    <div className="center">
      <form className="login" onSubmit={submit}>
        <img width="64" height="64" src="/icon.svg" alt="" />
        <h1>My XTB Ultra</h1>
        <p className="muted"><label htmlFor="access-code">Saisis ton code d’accès.</label></p>
        <input id="access-code" name="access-code" autoComplete="current-password"
               aria-invalid={Boolean(error)} aria-describedby={error ? 'login-error' : undefined} className="input" type="password" autoFocus value={value} placeholder="Code d'accès"
               onChange={(e) => setValue(e.target.value)} />
        {error && <p id="login-error" className="down" role="alert">{error}</p>}
        <p><button className="btn primary" disabled={!value.trim()}>Entrer</button></p>
        <a className="btn" href="#demo">Essayer la démo</a>
      </form>
    </div>
  )
}
