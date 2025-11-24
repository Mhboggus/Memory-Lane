from __future__ import annotations
from typing import Dict, List, Optional
from threading import Lock
from pathlib import Path
import random

from .models import GameState, Player, new_player

IMAGE_FOLDER = Path(__file__).resolve().parent.parent.parent / "cards"

# Placeholder prompts pool (30 items)
PROMPTS = [
    "Show me your best vacation memory",
    "A moment that made you laugh out loud",
    "Something that reminds you of childhood",
    "Your favorite meal or food experience",
    "A time you felt proud of yourself",
    "The most beautiful place you've been",
    "A memory with your best friend",
    "Something that represents your hobby",
    "A moment of pure joy",
    "Your favorite celebration or party",
    "A time you tried something new",
    "Something that makes you feel at home",
    "Your most adventurous moment",
    "A memory from a special occasion",
    "Something that represents love",
    "Your favorite season captured in a photo",
    "A time you felt grateful",
    "The funniest thing that ever happened",
    "A memory with family",
    "Something that inspired you",
    "Your favorite place to relax",
    "A moment of achievement",
    "Something that represents freedom",
    "Your favorite animal encounter",
    "A time you felt surprised",
    "Something beautiful you created",
    "A memory that makes you smile",
    "Your favorite way to spend free time",
    "A moment of connection with someone",
    "Something that represents who you are"
]

class GameManager:
    def __init__(self):
        self._lock = Lock()
        self.state = GameState()
        self._load_images()

    def _load_images(self):
        if not IMAGE_FOLDER.exists():
            raise RuntimeError(f"Image folder not found: {IMAGE_FOLDER}")
        images = [p.name for p in IMAGE_FOLDER.iterdir() if p.is_file() and p.suffix.lower() in {'.jpg', '.jpeg', '.png', '.gif'}]
        random.shuffle(images)
        self.state.deck = images

    # Player operations
    def join_player(self, username: str, icon: str) -> Player:
        with self._lock:
            player = new_player(username, icon)
            self.state.players[player.id] = player
            self._deal_initial_hand(player)
            return player

    def _deal_initial_hand(self, player: Player):
        draw = self._draw_cards(6)
        player.currentHand.extend(draw)

    def _draw_cards(self, n: int) -> List[str]:
        cards = []
        for _ in range(n):
            if not self.state.deck:
                break
            cards.append(self.state.deck.pop())
        return cards

    def start_round(self, prompt: Optional[str] = None):
        """Start a round with given prompt or pick random if None"""
        with self._lock:
            self.state.currentPrompt = prompt if prompt else random.choice(PROMPTS)
            self.state.submissions.clear()
            for p in self.state.players.values():
                p.submittedCard = None
            self.state.roundActive = True
            self.state.phase = "round"
            self.state.roundWinnerPlayerId = None
            self.state.roundWinningCardId = None
    
    def get_random_prompt(self) -> str:
        """Get a random prompt from the pool"""
        return random.choice(PROMPTS)

    def submit_card(self, player_id: str, card_id: str) -> bool:
        with self._lock:
            player = self.state.players.get(player_id)
            if not player or not self.state.roundActive:
                return False
            if card_id not in player.currentHand:
                return False
            if player.submittedCard is not None:
                return False  # already submitted
            player.submittedCard = card_id
            self.state.submissions[player_id] = card_id
            # remove from hand
            player.currentHand.remove(card_id)
            # If all submitted switch phase to reveal
            if self.all_submitted_locked():
                self.state.phase = "reveal"
            return True

    def all_submitted(self) -> bool:
        with self._lock:
            if not self.state.roundActive:
                return False
            active_players = len(self.state.players)
            return len(self.state.submissions) == active_players and active_players > 0

    def all_submitted_locked(self) -> bool:
        # internal use assumes lock held
        if not self.state.roundActive:
            return False
        active_players = len(self.state.players)
        return len(self.state.submissions) == active_players and active_players > 0

    def redeal_after_round(self):
        with self._lock:
            if not self.state.roundActive:
                return False
            if self.state.phase != "reveal":
                return False
            # Move submitted cards to discard pile
            for card in self.state.submissions.values():
                self.state.discardPile.append(card)
            # Deal one new card to each player (they already lost one from hand)
            for p in self.state.players.values():
                new_cards = self._draw_cards(1)
                p.currentHand.extend(new_cards)
                p.submittedCard = None
            # Reset round state
            self.state.currentPrompt = None
            self.state.submissions.clear()
            self.state.roundActive = False
            self.state.phase = "idle"
            return True

    def select_winner_and_advance(self, card_id: str) -> bool:
        with self._lock:
            if self.state.phase != "reveal" or not self.state.roundActive:
                return False
            # find player id
            winner_player_id = None
            for pid, cid in self.state.submissions.items():
                if cid == card_id:
                    winner_player_id = pid
                    break
            if not winner_player_id:
                return False
            self.state.roundWinnerPlayerId = winner_player_id
            self.state.roundWinningCardId = card_id
            # perform redeal
            self.redeal_after_round()
            # auto start next round if players and deck available
            if self.state.players and self.state.deck:
                self.start_round()  # random prompt
            return True

    def get_host_state(self) -> Dict:
        with self._lock:
            return self.state.serialize_for_host()

    def get_player_state(self, player_id: str) -> Dict:
        with self._lock:
            return self.state.serialize_for_player(player_id)

manager = GameManager()
