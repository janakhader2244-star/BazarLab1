# Bazar.com – Lab 1 Design Document

**Course:** Distributed and Operating Systems  
**Project:** Multi-tier Online Book Store  
**Technology:** Python, Flask, SQLite, Docker Compose

## 1. Introduction

Bazar.com is a simple distributed online bookstore that sells four books. The objective of this project is to demonstrate a multi-tier architecture using independent microservices that communicate through HTTP REST APIs.

The application supports searching for books by topic, retrieving book information, and purchasing books. It also maintains persistent catalog and order data.

## 2. System Architecture

The system consists of three independent microservices:

**Front-end Service (Port 5000):** Receives requests from clients and forwards them to the appropriate backend service. It supports search, info, and purchase operations.

**Catalog Service (Port 5001):** Stores information about the four books, including their IDs, titles, topics, prices, and available quantities. It supports searching, retrieving information, and updating book prices or stock quantities.

**Order Service (Port 5002):** Processes purchase requests. It communicates with the Catalog Service to verify availability and decrease the stock quantity. Successful purchases are recorded in an order database.

Each service runs inside a separate Docker container, and Docker Compose manages their deployment and communication.

## 3. REST API Design

The application implements the following REST endpoints:

| Method | Endpoint | Description |
|---|---|---|
| GET | /search/{topic} | Find books by topic |
| GET | /info/{item_id} | Retrieve book details |
| POST | /purchase/{item_id} | Purchase a book |
| PUT | /update/{item_id} | Update price or stock |

The client communicates with the Front-end Service, which forwards requests to the backend. The update endpoint is exposed by the Catalog Service.

All responses use JSON.

## 4. How the System Works

When a user searches for books, the Front-end sends a request to the Catalog Service. The Catalog searches its SQLite database and returns matching book titles and IDs.

When a user requests book information, the Catalog returns the book's title, quantity, and price.

For a purchase, the Front-end forwards the request to the Order Service. The Order Service first checks the stock through the Catalog Service. If the book is available, it requests a stock decrement of one and records the successful purchase in SQLite.

The Order Service also prints a log message in the required format:

`bought book RPCs for Noobs`

If a book is unavailable, the system rejects the purchase with HTTP status 409.

## 5. Persistence and Concurrent Requests

SQLite is used for persistent storage because it is lightweight and does not require a separate database server.

The Catalog and Order services use separate SQLite databases stored in Docker volumes. This allows data to survive container deletion and recreation.

Flask supports concurrent requests through threaded request handling. The Catalog uses a conditional SQL UPDATE statement that prevents the stock quantity from becoming negative.

During testing, ten concurrent purchase requests were submitted when six copies were available. Six requests succeeded with HTTP 200, four were rejected with HTTP 409, and the final stock quantity was zero.

## 6. Design Decisions and Trade-offs

Python and Flask were selected because they are simple, lightweight, and suitable for implementing small REST microservices.

SQLite was chosen instead of a heavyweight database such as MySQL. This simplifies deployment, although SQLite has limitations for larger applications with heavy concurrent writes.

Docker Compose provides an easy way to deploy the services together and configure their networking and persistent volumes.

Separating the system into three services improves modularity, but it also introduces network communication overhead and possible service failures.

## 7. Limitations and Future Improvements

The system has several limitations:

- Stock updates and order logging are not part of one distributed transaction. A failure while saving an order could leave the stock decreased without a matching order record.
- The application does not include user authentication or payment processing.
- Stock replenishment is performed through the update API rather than an automatic scheduling mechanism.
- The application uses Flask's development server, which is intended for testing rather than production deployment.

Future improvements could include a transaction or recovery mechanism, authentication, automated restocking, additional tests, and a graphical user interface.

## 8. How to Run the Application

The project requires Docker with Docker Compose.

Open a terminal in the project directory and run:

```bash
docker compose up --build -d
```

Verify the running services:

```bash
docker compose ps
```

Example client requests:

```bash
curl http://localhost:5000/info/2
```

```bash
curl -X POST http://localhost:5000/purchase/2
```

To view service logs:

```bash
docker compose logs
```

To stop the services without deleting the stored data:

```bash
docker compose down
```

## 9. Conclusion

Bazar.com demonstrates a distributed multi-tier application using REST communication, three independent microservices, SQLite persistence, and Docker Compose.

The tests confirmed successful book searches, information retrieval, purchases, persistent storage, out-of-stock handling, and concurrent request processing.
