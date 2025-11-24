from __future__ import annotations
from typing import List, Dict, Optional
from pydantic import BaseModel
import uuid

class Player(BaseModel):
    id: str
    username: str
    icon: str
    currentHand: List[str] = []  # card ids (filenames)
    submittedCard: Optional[str] = None

class GameState(BaseModel):
    players: Dict[str, Player] = {}
    deck: List[str] = []  # remaining undealt card ids
    discardPile: List[str] = []  # fully spent cards (submitted already)
    currentPrompt: Optional[str] = None
    submissions: Dict[str, str] = {}  # player_id -> card_id
    roundActive: bool = False
    phase: str = "idle"  # idle | round | reveal
    roundWinnerPlayerId: Optional[str] = None
    roundWinningCardId: Optional[str] = None

    def serialize_for_host(self) -> Dict:
        return self.dict()

    def serialize_for_player(self, player_id: str) -> Dict:
        player = self.players.get(player_id)
        return {
            "you": player.dict() if player else None,
            "players": {pid: {"username": p.username, "icon": p.icon, "submitted": p.submittedCard is not None} for pid, p in self.players.items()},
            "currentPrompt": self.currentPrompt,
            "submissionsCount": len(self.submissions),
            "roundActive": self.roundActive,
            "phase": self.phase,
            "winner": {
                "playerId": self.roundWinnerPlayerId,
                "cardId": self.roundWinningCardId,
            } if self.roundWinnerPlayerId else None,
        }

def new_player(username: str, icon: str) -> Player:
    return Player(id=str(uuid.uuid4()), username=username, icon=icon)
