import React from 'react';
import { getApiBase } from '../hooks';

export default function CardGrid({ cards, onSelect, disabled, onView }) {
  return (
    <div className="grid">
      {cards.map(c => (
        <div key={c} className="card" onClick={() => !disabled && onSelect(c)}>
          <img
            src={`${getApiBase().replace(/\/$/, '')}/cards/${c}`}
            alt={c}
            onError={(e) => {
              const src = e.target.src;
              const ts = new Date().toISOString();
              console.error('[ImageError][Grid]', { ts, src, apiBase: getApiBase(), origin: window.location.origin });
              try {
                fetch(src, { method: 'HEAD', cache: 'no-store' })
                  .then(r => {
                    console.error('[ImageError][Grid][HEAD]', {
                      src,
                      ok: r.ok,
                      status: r.status,
                      statusText: r.statusText,
                      contentLength: r.headers.get('content-length'),
                      contentType: r.headers.get('content-type'),
                      cors: r.headers.get('access-control-allow-origin'),
                    });
                  })
                  .catch(err => console.error('[ImageError][Grid][HEAD fetch failed]', src, err.message));
              } catch (err) {
                console.error('[ImageError][Grid][HEAD initiation failed]', src, err.message);
              }
              e.target.style.opacity = 0.6;
            }}
          />
          {onView && <button type="button" className="view-btn" onClick={(e)=>{e.stopPropagation(); onView(c);}}>View</button>}
        </div>
      ))}
    </div>
  );
}
