# UniSpace

> Intelligent Multi-Campus Resource & Space Management Platform

## Proprietary Notice

This repository contains proprietary and confidential software.

Copyright © 2026 Divney.

All rights reserved. No part of this project may be copied, reproduced,
distributed, modified, or commercialised without prior written permission
from the project owner.

---

## Overview

UniSpace is a scalable resource and space management platform designed for universities, colleges, TVETs, training institutions, innovation hubs, and educational organisations.

The platform enables institutions to manage campuses, buildings, classrooms, laboratories, meeting rooms, equipment, and other shared resources through a centralized booking and approval system.

UniSpace aims to improve resource utilisation, eliminate scheduling conflicts, streamline approval workflows, and provide actionable analytics for institutional decision-making.

For local installation and first institution onboarding, see
[Run UniSpace locally](docs/LOCAL_V1.md).

---

## Vision

To become the leading African platform for intelligent campus resource management by helping institutions maximise the utilisation of physical assets through efficient scheduling, automation, and data-driven insights.

---

## Problem Statement

Many institutions still rely on fragmented processes such as:

- Manual booking forms
- Email requests
- WhatsApp groups
- Paper registers
- Excel spreadsheets

These approaches often lead to:

- Double bookings
- Poor resource visibility
- Approval delays
- Administrative overhead
- Underutilized facilities
- Lack of analytical reporting

UniSpace provides a centralized solution that addresses these challenges while remaining scalable for multiple institutions and campuses.

---

## MVP Features

### Authentication & Access Control

- JWT Authentication
- Role-Based Access Control
- Multi-role user support
- Institutional account management

### Institution Management

- Institution management
- Campus management
- Building management

### Resource Management

- Resource categories
- Resource inventory
- Resource features
- Maintenance scheduling

### Booking Management

- Resource reservations
- Booking approvals
- Booking cancellation
- Conflict detection

### Notifications

- In-app notifications
- Email notifications

### Analytics

- Booking statistics
- Resource utilisation
- Campus activity reports
- Administrative dashboards

---

## User Roles

### Super Admin

Platform-wide management.

Responsibilities:

- Manage institutions
- System monitoring
- Platform configuration

### Institution Admin

Manages an institution.

Responsibilities:

- Manage campuses
- Manage users
- Assign roles
- View reports

### Campus Manager

Manages campus resources.

Responsibilities:

- Resource administration
- Approval workflows
- Maintenance scheduling

### Lecturer

Responsibilities:

- View resources
- Book resources
- Track reservations

### Student

Responsibilities:

- Search resources
- Request bookings
- View booking history

---

## High-Level Architecture

```text
React Frontend
        │
        ▼
Django REST API
        │
        ▼
PostgreSQL Database
        │
        ▼
Analytics Engine
```

---

## Technology Stack

### Frontend

- React
- React Router
- Axios
- Material UI
- Recharts

### Backend

- Django
- Django REST Framework
- Simple JWT

### Database

- PostgreSQL

### Deployment

- Vercel (Frontend)
- Render (Backend)
- Neon PostgreSQL

---
