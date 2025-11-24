import React from 'react';
import { useSwipeable } from 'react-swipeable';
import { getApiBase } from '../hooks';
import { Check, Eye, ArrowLeft, ArrowRight } from 'lucide-react';

export default function CardCarousel({ cards, onSubmit, disabled, onView }) {
  const [index, setIndex] = React.useState(0);
  const [submitting, setSubmitting] = React.useState(false);
  const [justSubmitted, setJustSubmitted] = React.useState(false);

  const go = (delta) => {
    setIndex(i => {
      const next = i + delta;
      if (next < 0) return 0;
      if (next >= cards.length) return cards.length - 1;
      return next;
    });
  };

  const handlers = useSwipeable({
    onSwipedLeft: () => go(1),
    onSwipedRight: () => go(-1),
    trackMouse: true,
  });

  const current = cards[index];

  const submit = async () => {
    if (disabled || submitting) return;
    setSubmitting(true);
    try {
      await onSubmit(current);
      setJustSubmitted(true);
      setTimeout(() => setJustSubmitted(false), 2000);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="carousel-wrapper" {...handlers}>
      <div className="carousel-controls">
        <button type="button" onClick={()=>go(-1)} disabled={index===0} className="nav-btn"><ArrowLeft size={20} /></button>
        <div className="carousel-index">{index+1}/{cards.length}</div>
        <button type="button" onClick={()=>go(1)} disabled={index===cards.length-1} className="nav-btn"><ArrowRight size={20} /></button>
      </div>
      <div className="carousel-card">
        {current ? (
          <img
            src={`${getApiBase().replace(/\/$/, '')}/cards/${current}`}
            alt={current}
            onClick={()=>onView && onView(current)}
            onError={(e) => {
              const src = e.target.src;
              const ts = new Date().toISOString();
              console.error('[ImageError][Carousel]', { ts, src, apiBase: getApiBase(), origin: window.location.origin });
              // Attempt a HEAD fetch for richer diagnostics (status, headers)
              try {
                fetch(src, { method: 'HEAD', cache: 'no-store' })
                  .then(r => {
                    console.error('[ImageError][Carousel][HEAD]', {
                      src,
                      ok: r.ok,
                      status: r.status,
                      statusText: r.statusText,
                      contentLength: r.headers.get('content-length'),
                      contentType: r.headers.get('content-type'),
                      cors: r.headers.get('access-control-allow-origin'),
                    });
                  })
                  .catch(err => {
                    console.error('[ImageError][Carousel][HEAD fetch failed]', src, err.message);
                  });
              } catch (err) {
                console.error('[ImageError][Carousel][HEAD initiation failed]', src, err.message);
              }
              e.target.style.opacity = 0.6;
            }}
          />
        ) : <div className="empty">No cards</div>}
      </div>
      <div className="carousel-actions">
        <button type="button" onClick={()=>onView && onView(current)} className="view-large"><Eye size={18} /> View</button>
        <button type="button" onClick={submit} disabled={disabled || submitting} className={`submit-card ${justSubmitted? 'submitted':''}`}>
          {justSubmitted ? (<><Check size={18}/> Submitted!</>) : 'Submit This Card'}
        </button>
      </div>
    </div>
  );
}