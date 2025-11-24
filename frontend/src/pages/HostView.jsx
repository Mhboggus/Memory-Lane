import React from 'react';
import { postJSON, useHostWebSocket, getApiBase } from '../hooks';
import ReactModal from '../components/Modal';

export default function HostView() {
  const [state, setState] = React.useState(null);
  const [prompt, setPrompt] = React.useState('');
  const [startError, setStartError] = React.useState('');
  const [redealError, setRedealError] = React.useState('');

  // Fetch initial state on mount
  React.useEffect(() => {
    fetch(`${getApiBase().replace(/\/$/, '')}/state`)
      .then(r => r.json())
      .then(data => setState(data))
      .catch(err => console.error('Failed to fetch initial state:', err));
  }, []);

  useHostWebSocket(msg => {
    if (msg.type === 'host_update') setState(msg.data);
  });

  const startGame = async () => {
    setStartError('');
    try { 
      const result = await postJSON('/start-game', {}); 
      console.log('Game started with prompt:', result.prompt);
    } catch (e) { 
      setStartError(e.message); 
    }
  };

  const startRound = async (e) => {
    e.preventDefault(); setStartError('');
    try { await postJSON('/start-round', { prompt }); setPrompt(''); } catch (e) { setStartError(e.message); }
  };

  const redeal = async () => {
    setRedealError('');
    try { await postJSON('/redeal', {}); } catch (e) { setRedealError(e.message); }
  };

  const allSubmitted = state && state.phase === 'reveal';
  const playerCount = Object.keys(state?.players || {}).length;
  const hasPlayers = playerCount > 0;
  const [viewCard, setViewCard] = React.useState(null);
  const selectWinner = async (cardId) => {
    try { await postJSON('/select-winner', { cardId }); } catch(e){ console.error(e); }
  };

  return (
    <div className="container">
      <h2>Host View</h2>
      <section className="panel">
        <h3>Players ({playerCount})</h3>
        {!hasPlayers && <p className="info">Waiting for players to join...</p>}
        <ul className="players">
          {Object.values(state?.players || {}).map(p => (
            <li key={p.id}>{p.icon} {p.username} {p.submittedCard ? '✓' : ''}</li>
          ))}
        </ul>
      </section>

      {!state?.roundActive && hasPlayers && (
        <div className="panel">
          <h3>Start New Round</h3>
          <button onClick={startGame} className="big-button">🎮 Start Game (Random Prompt)</button>
          <p style={{margin: '1rem 0', textAlign: 'center'}}>— or —</p>
          <form onSubmit={startRound}>
            <input value={prompt} onChange={e=>setPrompt(e.target.value)} placeholder="Enter custom prompt" required />
            <button>Start with Custom Prompt</button>
          </form>
          {startError && <p className="error">{startError}</p>}
        </div>
      )}

      {state?.roundActive && (
        <div className="panel">
          <h3>Current Prompt</h3>
          <p className="prompt-display">{state.currentPrompt}</p>
        </div>
      )}

      {state?.roundActive && !allSubmitted && <p>Waiting for submissions ({Object.keys(state.submissions).length}/{Object.keys(state.players).length})...</p>}

      {allSubmitted && (
        <div className="panel">
          <h3>Submissions (Select Winner)</h3>
          <div className="grid submissions">
            {Object.entries(state.submissions).map(([pid, card]) => (
              <div key={pid} className="card submission" onClick={() => selectWinner(card)}>
                <img src={`${getApiBase().replace(/\/$/, '')}/cards/${card}`} alt={card} onClick={(e)=>{e.stopPropagation(); setViewCard(card);}} />
              </div>
            ))}
          </div>
          {redealError && <p className="error">{redealError}</p>}
        </div>
      )}
      <ReactModal open={!!viewCard} onClose={()=>setViewCard(null)}>
        {viewCard && <img className="modal-img" src={`${getApiBase().replace(/\/$/, '')}/cards/${viewCard}`} alt={viewCard} />}
      </ReactModal>
    </div>
  );
}
