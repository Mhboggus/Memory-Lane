import React from 'react';
import { useNavigate } from 'react-router-dom';
import { postJSON } from '../hooks';

const ICONS = ['😀','😎','🧠','🐱','🚀','🎉','🌟','🦊'];

export default function Join() {
  const [username, setUsername] = React.useState('');
  const [icon, setIcon] = React.useState(ICONS[0]);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState('');
  const nav = useNavigate();

  const submit = async (e) => {
    e.preventDefault();
    setLoading(true); setError('');
    try {
      const data = await postJSON('/join', { username, icon });
      localStorage.setItem('playerId', data.playerId);
      nav('/game');
    } catch (err) {
      setError(err.message);
    } finally { setLoading(false); }
  };

  return (
    <div className="container">
      <h2>Join Game</h2>
      <form onSubmit={submit} className="panel">
        <label>Username
          <input value={username} onChange={e=>setUsername(e.target.value)} required />
        </label>
        <div className="icon-select">
          {ICONS.map(i => (
            <button type="button" key={i} className={i===icon?'selected':''} onClick={()=>setIcon(i)}>{i}</button>
          ))}
        </div>
        <button disabled={loading || !username}>Join</button>
        {error && <p className="error">{error}</p>}
      </form>
    </div>
  );
}
