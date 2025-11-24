import React from 'react';
import { postJSON, usePlayerWebSocket, getApiBase } from '../hooks';
// import CardGrid from '../components/CardGrid';
import ReactModal from '../components/Modal';
import CardCarousel from '../components/CardCarousel';

export default function PlayerGame() {
  const playerId = localStorage.getItem('playerId');
  const [state, setState] = React.useState(null);
  const [submitting, setSubmitting] = React.useState(false);
  const [submitError, setSubmitError] = React.useState('');

  usePlayerWebSocket(playerId, msg => {
    if (msg.type === 'player_update') setState(msg.data);
  });

  if (!playerId) return <div className="container"><p>No playerId stored. Go to Join page.</p></div>;

  const submitCard = async (cardId) => {
    if (submitting) return;
    setSubmitting(true); setSubmitError('');
    try {
      await postJSON('/submit-card', { playerId, cardId });
    } catch (e) { setSubmitError(e.message); } finally { setSubmitting(false); }
  };
  const [viewCard, setViewCard] = React.useState(null);

  const hand = state?.you?.currentHand || [];
  const roundActive = state?.roundActive;
  const prompt = state?.currentPrompt;
  const alreadySubmitted = state?.you?.submittedCard != null;

  return (
    <div className="container">
      <h2>Your Hand</h2>
      {prompt && <h3>Prompt: {prompt}</h3>}
      {!prompt && <p>Waiting for host to start next round...</p>}
      {alreadySubmitted && <p className="info">Submitted! Waiting for others...</p>}
      <CardCarousel
        cards={hand}
        onSubmit={submitCard}
        disabled={!roundActive || alreadySubmitted}
        onView={setViewCard}
      />
      {submitError && <p className="error">{submitError}</p>}
      <p>Players submitted: {state?.submissionsCount ?? 0}</p>
      <ReactModal open={!!viewCard} onClose={()=>setViewCard(null)}>
        {viewCard && (
          <img
            className="modal-img"
            src={`${getApiBase().replace(/\/$/, '')}/cards/${viewCard}`}
            alt={viewCard}
            onError={(e) => { console.error('Image load error:', e.target.src); e.target.style.opacity = 0.6; }}
          />
        )}
      </ReactModal>
    </div>
  );
}
