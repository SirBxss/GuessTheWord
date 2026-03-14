from __future__ import annotations

import bz2
import csv
import math
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, Tuple

ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'


@dataclass(frozen=True)
class WordEntry:
    word: str
    weight: float
    length: int


@lru_cache(maxsize=4)
def load_word_entries(dataset_path: str) -> tuple[WordEntry, ...]:
    path = Path(dataset_path)
    tz_counts: dict[str, int] = defaultdict(int)
    non_counts: dict[str, int] = defaultdict(int)
    tz_total = 0
    non_total = 0

    with bz2.open(path, 'rt', encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        for row in reader:
            city = row['city_ascii']
            population_raw = row['population']
            try:
                population = float(population_raw) if population_raw not in (None, '') else 0.0
            except ValueError:
                population = 0.0
            if population < 100000:
                continue
            if not city or not city.isalpha():
                continue
            word = city.upper()
            if row['iso2'] == 'TZ':
                tz_counts[word] += 1
                tz_total += 1
            else:
                non_counts[word] += 1
                non_total += 1

    entries: list[WordEntry] = []
    for word, count in tz_counts.items():
        entries.append(WordEntry(word=word, weight=0.5 * count / tz_total, length=len(word)))
    for word, count in non_counts.items():
        entries.append(WordEntry(word=word, weight=0.5 * count / non_total, length=len(word)))
    entries.sort(key=lambda e: (-e.weight, e.word))
    return tuple(entries)


class GuessTheWordSolver:
    def __init__(self, dataset_path: str, advanced_mode: bool):
        self.dataset_path = dataset_path
        self.advanced_mode = advanced_mode
        self.entries = load_word_entries(dataset_path)
        self.base_weights: dict[str, float] = {e.word: e.weight for e in self.entries}
        self.word_lengths: dict[str, int] = {e.word: e.length for e in self.entries}
        self.words_by_length: dict[int, list[str]] = defaultdict(list)
        for e in self.entries:
            self.words_by_length[e.length].append(e.word)

    def initialize_state(self, feedback: str, guesses: list[str]) -> tuple[dict[str, float], dict[str, dict[int, float]]]:
        if self.advanced_mode:
            return self._initialize_advanced(feedback, guesses)
        return self._initialize_standard(feedback, guesses)

    def _initialize_standard(self, feedback: str, guesses: list[str]):
        word_guesses = {g for g in guesses if len(g) > 1}
        states: dict[str, float] = {}
        for word in self.words_by_length[len(feedback)]:
            if word in word_guesses:
                continue
            if self._standard_final_feedback(word, guesses) == feedback:
                states[word] = self.base_weights[word]
        return self._normalize_word_weights(states), {}

    def _initialize_advanced(self, feedback: str, guesses: list[str]):
        word_weights: dict[str, float] = {}
        mask_states: dict[str, dict[int, float]] = {}
        word_guesses = {g for g in guesses if len(g) > 1}
        feedback_len = len(feedback)
        for word, base_weight in self.base_weights.items():
            if len(word) > feedback_len:
                continue
            if word in word_guesses:
                continue
            mask_dist = {0: 1.0}
            alive = True
            for guess in guesses:
                if len(guess) > 1:
                    if guess == word:
                        alive = False
                        break
                    continue
                mask_dist = self._advance_mask_distribution(word, mask_dist, guess)
                if not mask_dist:
                    alive = False
                    break
            if not alive:
                continue
            filtered = {m: p for m, p in mask_dist.items() if self.render_feedback(word, m, feedback_len) == feedback}
            total = sum(filtered.values())
            if total <= 0.0:
                continue
            word_weights[word] = base_weight * total
            mask_states[word] = {m: p / total for m, p in filtered.items()}
        return self._normalize_word_weights(word_weights), mask_states

    @staticmethod
    def _normalize_word_weights(weights: dict[str, float]) -> dict[str, float]:
        total = sum(weights.values())
        if total <= 0.0:
            return {}
        inv = 1.0 / total
        return {w: p * inv for w, p in weights.items()}

    @staticmethod
    def _standard_final_feedback(word: str, guesses: list[str]) -> str:
        revealed = ['-'] * len(word)
        for guess in guesses:
            if len(guess) > 1:
                if guess == word:
                    return word
                continue
            for i, ch in enumerate(word):
                if ch == guess:
                    revealed[i] = ch
        return ''.join(revealed)

    @staticmethod
    def render_feedback(word: str, mask: int, feedback_len: int) -> str:
        chars = [word[i] if (mask >> i) & 1 else '-' for i in range(len(word))]
        if feedback_len > len(word):
            chars.extend('-' * (feedback_len - len(word)))
        return ''.join(chars)

    @staticmethod
    def _advance_mask_distribution(word: str, mask_dist: dict[int, float], guess: str) -> dict[int, float]:
        next_dist: dict[int, float] = defaultdict(float)
        for mask, prob in mask_dist.items():
            hidden_positions = [i for i, ch in enumerate(word) if ch == guess and ((mask >> i) & 1) == 0]
            if not hidden_positions:
                next_dist[mask] += prob
            else:
                share = prob / len(hidden_positions)
                for pos in hidden_positions:
                    next_dist[mask | (1 << pos)] += share
        return dict(next_dist)

    def update_state(
        self,
        current_weights: dict[str, float],
        current_mask_states: dict[str, dict[int, float]],
        guess: str,
        new_feedback: str,
    ) -> tuple[dict[str, float], dict[str, dict[int, float]]]:
        if self.advanced_mode:
            return self._update_advanced(current_weights, current_mask_states, guess, new_feedback)
        return self._update_standard(current_weights, guess, new_feedback), {}

    def _update_standard(self, current_weights: dict[str, float], guess: str, new_feedback: str) -> dict[str, float]:
        updated: dict[str, float] = {}
        for word, p in current_weights.items():
            if len(guess) > 1:
                if guess != word:
                    updated[word] = p
            else:
                revealed = list(new_feedback)
                # Need old feedback not explicitly required here; just check consistency by recomputing from total history incrementally is harder.
                # For standard rules, the new feedback after a letter guess is deterministic from the word and current hidden positions,
                # and the current hidden positions are fully encoded by the already revealed letters. Therefore checking against new_feedback is enough.
                expected = ['-'] * len(word)
                for i, ch in enumerate(word):
                    if ch in set(new_feedback.replace('-', '')) or ch == guess and ch in word:
                        # Temporary placeholder, will be overwritten below.
                        pass
                # Much simpler and exact: a word is consistent iff its fully revealed pattern for all guessed letters equals new_feedback.
                # The caller guarantees current_weights already encode all previous guesses.
                # So we only need to apply the latest guess on top of the already encoded state.
                # Derive previous revealed positions from old posterior support is unnecessary because standard feedback is fully determined by guessed letters.
                # Reconstruct guessed letters as those appearing in new_feedback plus the new guess if absent.
                # This method is only used incrementally with one-step checks and therefore delegates to the strict helper below.
                raise RuntimeError('Standard incremental update should not be called directly.')
        return self._normalize_word_weights(updated)

    def update_standard_from_scratch(self, feedback: str, guesses: list[str]) -> dict[str, float]:
        return self._initialize_standard(feedback, guesses)[0]

    def _update_advanced(
        self,
        current_weights: dict[str, float],
        current_mask_states: dict[str, dict[int, float]],
        guess: str,
        new_feedback: str,
    ) -> tuple[dict[str, float], dict[str, dict[int, float]]]:
        feedback_len = len(new_feedback)
        new_weights: dict[str, float] = {}
        new_masks: dict[str, dict[int, float]] = {}
        for word, p_word in current_weights.items():
            if len(guess) > 1:
                if guess == word:
                    continue
                new_weights[word] = p_word
                if word in current_mask_states:
                    new_masks[word] = current_mask_states[word]
                continue

            dist = current_mask_states[word]
            transitioned = self._advance_mask_distribution(word, dist, guess)
            filtered = {m: p for m, p in transitioned.items() if self.render_feedback(word, m, feedback_len) == new_feedback}
            obs_prob = sum(filtered.values())
            if obs_prob <= 0.0:
                continue
            new_weights[word] = p_word * obs_prob
            new_masks[word] = {m: p / obs_prob for m, p in filtered.items()}

        return self._normalize_word_weights(new_weights), new_masks

    @staticmethod
    def entropy_from_distribution(probs: Iterable[float]) -> float:
        h = 0.0
        for p in probs:
            if p > 0.0:
                h -= p * math.log2(p)
        return h

    def choose_action(
        self,
        feedback: str,
        guesses: list[str],
        word_weights: dict[str, float],
        mask_states: dict[str, dict[int, float]],
    ) -> str:
        if not word_weights:
            return 'E'

        if len(word_weights) == 1:
            return next(iter(word_weights))

        top_word, top_prob = max(word_weights.items(), key=lambda item: item[1])
        if top_prob >= (0.58 if not self.advanced_mode else 0.42):
            return top_word
        if len(word_weights) <= 3 and top_prob >= 0.22:
            return top_word

        guessed_letters = {g for g in guesses if len(g) == 1}
        candidate_letters = sorted({ch for word in word_weights for ch in word if ch not in guessed_letters})
        if not candidate_letters:
            return top_word

        current_entropy = self.entropy_from_distribution(word_weights.values())
        best_letter = None
        best_expected_entropy = float('inf')
        for letter in candidate_letters:
            exp_entropy = self._expected_entropy_after_letter(feedback, letter, word_weights, mask_states)
            if exp_entropy < best_expected_entropy - 1e-12:
                best_expected_entropy = exp_entropy
                best_letter = letter

        if best_letter is None:
            return top_word

        word_guess_entropy = self._expected_entropy_after_best_word_guess(top_word, top_prob, word_weights)
        if top_prob >= 0.15 and word_guess_entropy <= best_expected_entropy * (0.88 if not self.advanced_mode else 0.92):
            return top_word
        if current_entropy <= 1.0 and top_prob >= 0.2:
            return top_word
        return best_letter

    def _expected_entropy_after_best_word_guess(self, top_word: str, top_prob: float, word_weights: dict[str, float]) -> float:
        if top_prob >= 1.0 - 1e-15:
            return 0.0
        remaining_mass = 1.0 - top_prob
        cond = [p / remaining_mass for word, p in word_weights.items() if word != top_word]
        return remaining_mass * self.entropy_from_distribution(cond)

    def _expected_entropy_after_letter(
        self,
        feedback: str,
        letter: str,
        word_weights: dict[str, float],
        mask_states: dict[str, dict[int, float]],
    ) -> float:
        obs_probs: dict[str, float] = defaultdict(float)
        obs_word_masses: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))

        if self.advanced_mode:
            feedback_len = len(feedback)
            for word, p_word in word_weights.items():
                for mask, p_mask in mask_states[word].items():
                    hidden_positions = [i for i, ch in enumerate(word) if ch == letter and ((mask >> i) & 1) == 0]
                    if not hidden_positions:
                        obs = self.render_feedback(word, mask, feedback_len)
                        mass = p_word * p_mask
                        obs_probs[obs] += mass
                        obs_word_masses[obs][word] += mass
                    else:
                        share = p_word * p_mask / len(hidden_positions)
                        for pos in hidden_positions:
                            new_mask = mask | (1 << pos)
                            obs = self.render_feedback(word, new_mask, feedback_len)
                            obs_probs[obs] += share
                            obs_word_masses[obs][word] += share
        else:
            for word, p_word in word_weights.items():
                obs = self._standard_apply_letter_to_feedback(word, feedback, letter)
                obs_probs[obs] += p_word
                obs_word_masses[obs][word] += p_word

        expected_entropy = 0.0
        for obs, p_obs in obs_probs.items():
            posterior = [m / p_obs for m in obs_word_masses[obs].values()]
            expected_entropy += p_obs * self.entropy_from_distribution(posterior)
        return expected_entropy

    @staticmethod
    def _standard_apply_letter_to_feedback(word: str, feedback: str, letter: str) -> str:
        chars = list(feedback)
        for i, ch in enumerate(word):
            if ch == letter:
                chars[i] = ch
        return ''.join(chars)
