name: Bug Report
description: Report a defect or unexpected behavior in APIGuard
title: "[Bug]: "
labels: ["bug"]
body:
  - type: markdown
    attributes:
      value: Thanks for taking the time to report a bug! Please fill out the sections below.
  - type: textarea
    id: description
    attributes:
      label: Describe the bug
      description: A clear and concise description of what the bug is.
    validations:
      required: true
  - type: textarea
    id: reproduce
    attributes:
      label: Steps to reproduce
      description: Steps to reproduce the behavior (endpoint, UI action, or command).
      placeholder: |
        1. Start the stack with `docker compose up -d`
        2. Send a request to `POST /api/v1/logs`
        3. Observe error...
    validations:
      required: true
  - type: textarea
    id: expected
    attributes:
      label: Expected behavior
      description: What you expected to happen instead.
    validations:
      required: true
  - type: textarea
    id: environment
    attributes:
      label: Environment
      description: OS, Python/Node version, Docker vs local, database backend (SQLite/MySQL 8).
      placeholder: |
        - OS: Windows 11 / Ubuntu 24.04
        - Runtime: Docker Compose / Local Python 3.11
        - Database: MySQL 8.0
  - type: textarea
    id: logs
    attributes:
      label: Relevant logs or screenshots
      description: Paste any sanitized stack traces or screenshots (do NOT include secrets or real tokens).
