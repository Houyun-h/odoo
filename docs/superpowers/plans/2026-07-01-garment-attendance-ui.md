# Garment Attendance UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Odoo backend XML views, actions, and menus for the garment attendance and wage module.

**Architecture:** Use Odoo native XML views over the existing ORM models so the UI reads and writes PostgreSQL through Odoo. Keep wage calculation logic in the existing upload service and expose model buttons only as small entry points.

**Tech Stack:** Odoo 19, Python ORM, XML views/actions/menus, TransactionCase tests.

---

### Task 1: Register Backend Navigation

**Files:**
- Modify: `custom_addons/garment_attendance_pay/__manifest__.py`
- Create: `custom_addons/garment_attendance_pay/views/garment_attendance_views.xml`
- Modify: `custom_addons/garment_attendance_pay/tests/test_attendance_pay.py`

- [x] Write a failing test asserting menu/action XML ids exist.
- [x] Run module tests and verify the missing XML ids fail.
- [x] Add XML actions, views, and menus.
- [x] Run module tests and verify they pass.

### Task 2: Add Wage Result Recompute Entry Point

**Files:**
- Modify: `custom_addons/garment_attendance_pay/models/attendance_models.py`
- Modify: `custom_addons/garment_attendance_pay/views/garment_attendance_views.xml`
- Modify: `custom_addons/garment_attendance_pay/tests/test_attendance_pay.py`

- [x] Write a failing test for a daily wage action returning the serialized wage.
- [x] Add a small model method used by a form header button.
- [x] Run module tests and verify they pass.
