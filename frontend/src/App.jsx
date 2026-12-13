import { useState } from 'react'
import heroImg from './assets/hero.png'
import reactLogo from './assets/react.svg'
import viteLogo from './assets/vite.svg'
import { getPlayer } from "./api/casinoApi";
import './App.css';
import PlayingCard from './Card';

function App() {
  //testing to see if cards work, delete 
  return (
    <div style={{ display: "flex", gap: "12px", padding: "24px", background: "#065f46", minHeight: "100vh" }}>
      <PlayingCard card="AS" size="sm" />
      <PlayingCard card="10H" size="md" />
      <PlayingCard card="KD" size="md" />
      <PlayingCard card="QC" size="lg" />
      <PlayingCard card="HIDDEN" size="md" />
    </div>
  );
}

export default App;