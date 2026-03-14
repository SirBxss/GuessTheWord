from __future__ import annotations

import logging
import sys
from pathlib import Path

from client import Agent
from solver import GuessTheWordSolver

logger = logging.getLogger(__name__)


class GuessTheWordAgent(Agent):
    _solver_cache: dict[bool, GuessTheWordSolver] = {}
    _opening_action_cache: dict[tuple[bool, str], str] = {}

    def __init__(self, run_id, agent_config):
        super().__init__(run_id, agent_config)
        env_name = agent_config['env'].lower()
        self.advanced_mode = 'advanced' in env_name
        if self.advanced_mode not in self._solver_cache:
            dataset_path = str(Path(__file__).with_name('worldcities.csv.bz2'))
            self._solver_cache[self.advanced_mode] = GuessTheWordSolver(dataset_path, self.advanced_mode)
        self.solver = self._solver_cache[self.advanced_mode]

        self.last_feedback: str | None = None
        self.last_guesses: list[str] = []
        self.word_weights: dict[str, float] = {}
        self.mask_states: dict[str, dict[int, float]] = {}

    def get_action(self, percept, request_info):
        feedback = percept['feedback']
        guesses = list(percept['guesses'])

        if self._can_update_incrementally(guesses):
            latest_guess = guesses[-1]
            try:
                if self.advanced_mode:
                    self.word_weights, self.mask_states = self.solver.update_state(
                        self.word_weights,
                        self.mask_states,
                        latest_guess,
                        feedback,
                    )
                else:
                    self.word_weights = self._update_standard_incremental(latest_guess, feedback)
                    self.mask_states = {}
            except Exception as exc:  # pragma: no cover - defensive fallback
                logger.warning('Incremental update failed (%s), recomputing from scratch.', exc)
                self.word_weights, self.mask_states = self.solver.initialize_state(feedback, guesses)
        else:
            self.word_weights, self.mask_states = self.solver.initialize_state(feedback, guesses)

        if not self.word_weights:
            self.word_weights, self.mask_states = self.solver.initialize_state(feedback, guesses)

        cache_key = (self.advanced_mode, feedback)
        if not guesses and cache_key in self._opening_action_cache:
            action = self._opening_action_cache[cache_key]
        else:
            action = self.solver.choose_action(feedback, guesses, self.word_weights, self.mask_states)
            if not guesses:
                self._opening_action_cache[cache_key] = action

        if len(action) == 1 and action in {g for g in guesses if len(g) == 1}:
            action = self._fallback_letter(guesses)
        if len(action) > 1 and action in {g for g in guesses if len(g) > 1}:
            action = self._fallback_letter(guesses)

        self.last_feedback = feedback
        self.last_guesses = guesses
        return action

    def _can_update_incrementally(self, guesses: list[str]) -> bool:
        return (
            self.last_feedback is not None
            and len(guesses) == len(self.last_guesses) + 1
            and guesses[:-1] == self.last_guesses
            and bool(self.word_weights)
        )

    def _update_standard_incremental(self, latest_guess: str, new_feedback: str) -> dict[str, float]:
        assert self.last_feedback is not None
        updated: dict[str, float] = {}
        if len(latest_guess) > 1:
            for word, p in self.word_weights.items():
                if word != latest_guess:
                    updated[word] = p
        else:
            for word, p in self.word_weights.items():
                expected = self.solver._standard_apply_letter_to_feedback(word, self.last_feedback, latest_guess)
                if expected == new_feedback:
                    updated[word] = p
        updated = self.solver._normalize_word_weights(updated)
        if updated:
            return updated
        return self.solver.update_standard_from_scratch(new_feedback, self.last_guesses + [latest_guess])

    @staticmethod
    def _fallback_letter(guesses: list[str]) -> str:
        guessed = {g for g in guesses if len(g) == 1}
        for letter in 'ETAOINSHRDLCUMWFGYPBVKJXQZ':
            if letter not in guessed:
                return letter
        return 'E'


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    GuessTheWordAgent.run(
        agent_config_file=sys.argv[1],
        parallel_runs=True,
        multiprocessing=False,
        run_limit=5000,
    )
