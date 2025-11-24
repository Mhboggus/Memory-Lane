import React from 'react';
import { Link } from 'react-router-dom';

export default function App() {
  return (
    <div className="container">
      <h1>Memory Lane Game</h1>
      <p>Local image-based party game.</p>
      <nav className="nav">
        <Link to="/join">Join Game</Link>
        <Link to="/host">Host View</Link>
      </nav>
    </div>
  );
}
