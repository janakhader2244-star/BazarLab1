
# Bazar.com - Lab 1

Distributed and Operating Systems

This project is a simple online bookstore with 4 books.

I used Python, Flask, SQLite, and Docker Compose.

The project has 3 services:
- Frontend: receives user requests
- Catalog: stores book information
- Order: handles book purchases

## How to Run

First, install Docker Desktop.

Open a terminal in the project folder and run:

docker compose up --build -d

## Test the Project

Search for books:

curl "http://localhost:5000/search/distributed%20systems"

Get book information:

curl http://localhost:5000/info/2

Purchase a book:

curl -X POST http://localhost:5000/purchase/2

## Stop the Project

docker compose down

## Documentation

The docs folder contains the Word report,
test results, and service logs.

