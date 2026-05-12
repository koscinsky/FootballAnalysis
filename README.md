# Football Match Analytics

A work-in-progress football analytics project focused on building a custom player impact scoring system based on match events and in-game activity.

The current version primarily focuses on:
- collecting match data from publicly available reports,
- building a public football match database,
- and experimenting with player impact evaluation models.

## Current Features

- match scraping from public reports,
- lineups and substitutions,
- goals and cards detection,
- player minutes calculation,
- simple Flask-based match viewer,
- basic player statistics generation.

## Goal Impact (Experimental)

The long-term goal of the project is to develop a metric that estimates a player's impact on the result while they are on the pitch.

Current concept:
- positive score for goals scored by the player's team,
- negative score for goals conceded,
- adjusted by minutes played.

The system is still experimental and under development.

## Project Status

This repository should currently be treated as a **prototype / research version** focused mainly on:
- data collection,
- match parsing,
- and metric design experimentation.

Planned future improvements include:
- migration from JSON to SQL,
- improved event weighting,
- more advanced statistical models,
- cleaner frontend and data visualization.

## Stack

- Python
- BeautifulSoup4
- Requests
- Flask
- JSON

## Data Source

Match data is collected from publicly available match reports on:

http://www.90minut.pl

This project is intended for educational and analytical purposes.