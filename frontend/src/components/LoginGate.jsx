import React, { useState } from 'react'

export default function LoginGate({ onDone, error }) {
  const [value, setValue] = useState('')

  function submit(e) {
    e.preventDefault()
    onDone(value.trim())
  }

  return (
    <div className="center">
      <form className="login" onSubmit={submit}>
        <h1>My XTB Ultra</h1>
        <p className="muted">Saisis ton code d'accès.</p>
        <input className="input" type="password" autoFocus value={value} placeholder="Code d'accès"
               onChange={(e) => setValue(e.target.value)} />
        {error && <p className="down" role="alert">{error}</p>}
        <p><button className="btn primary" disabled={!value.trim()}>Entrer</button></p>
      </form>
    </div>
  )
}
