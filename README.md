# GuessTheWord – Assignment 2.4

## Overview

This project contains a solution for **Assignment 2.4: GuessTheWord**.

The task is to build an agent for a Hangman-like word guessing game. The hidden words are sampled from the provided city dataset, and the agent must guess letters in a way that maximizes the score over many games.

This solution is designed to follow the assignment instructions closely and focuses on:
- using the provided city dataset
- modeling the required word distribution correctly
- supporting both **simple** and **advanced** environments
- using a probabilistic strategy instead of naive letter-frequency guessing

---

## Project Structure

```plaintext
GuessTheWord/
├── agent.py
├── solver.py
├── example.py
├── example2.py
├── README.md
├── solution-summary.md
├── data/
│   └── worldcities.csv
└── agent-configs/
    ├── simple-env.json
    └── advanced-env.json
```

### Main Files:
- **agent.py**
  
This is the main entry point of the project.
Its responsibilities are:
- loading the environment configuration 
- connecting to the game server 
- starting and managing game rounds 
- receiving observations from the server 
- requesting the next guess from the solver 
- sending guesses back to the server 
So `agent.py` is the communication layer between the local code and the assignment server.

- **solver.py**
  
This file contains the actual solving logic.
Its responsibilities are:
- loading and preprocessing the city dataset 
- building the candidate word space 
- assigning prior probabilities to words 
- updating beliefs after feedback 
- selecting the next guess using a probabilistic strategy 
So `solver.py` is the decision-making engine of the agent.

# Solution Idea

## 1. Word Source

The solver reads the provided city CSV file and extracts valid city names according to the assignment setup.

The words are normalized into the format expected by the game environment. This ensures that the agent only reasons over valid candidate words.

## 2. Prior Distribution

The hidden word distribution is not uniform.

The solver therefore does not assume that every city is equally likely. Instead, it uses the probability assumptions described in the assignment, including the distinction between:
- Tanzanian cities
- non-Tanzanian cities

This is important because the best guess depends not only on letter frequency, but also on how likely each word is under the true distribution.

## 3. Belief Update

After every guess, the environment returns feedback.

The solver updates its belief over candidate words after each observation.

### In the simple environment
- The update is mostly based on consistency filtering.

### In the advanced environment
- The feedback is noisier, so simple filtering is not enough.
- The solver performs a probabilistic update and keeps track of how likely each candidate word is given the returned feedback.

This makes the solver better aligned with the actual game rules.

# 4. Guess Strategy

The next guess is chosen using an information-driven strategy.

Instead of always choosing the most frequent unused letter, the solver tries to choose a letter that is expected to reduce uncertainty as much as possible.

This gives better performance than a purely greedy frequency-based strategy.

## Why the Code Is Split Into Two Files

The project is intentionally split into `agent.py` and `solver.py`.

This makes the solution:
- cleaner
- easier to debug
- easier to explain
- easier to improve without touching server communication

## How It Works
1. `agent.py` loads the selected config file.
2. It connects to the assignment server.
3. A game starts and the current pattern is received.
4. `agent.py` passes the game state to the solver.
5. `solver.py` updates its belief over possible words.
6. `solver.py` chooses the best next guess.
7. `agent.py` sends that guess to the server.
8. This repeats until the game ends.

## Requirements
Make sure you have:
- Python 3.10 or newer
- requests installed

Install the dependency with:
```bash
pip install requests
```
If needed, use:
```bash
pip3 install requests
```
# How to Run

## First, go into the project folder:

```bash
cd GuessTheWord
```

## Run the simple environment:

```bash
python3 agent.py agent-configs/simple-env.json
```

## Run the advanced environment:

```bash
python3 agent.py agent-configs/advanced-env.json
```

**If your system uses `python` instead of `python3`, then use:**

```bash
python agent.py agent-configs/simple-env.json
def python agent.py agent-configs/advanced-env.json
```

## Example Workflow:

```bash
dc GuessTheWord
pip3 install requests
python3 agent.py agent-configs/simple-env.json
python3 agent.py agent-configs/advanced-env.json
```