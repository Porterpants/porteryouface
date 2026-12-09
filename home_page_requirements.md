# Home Page Requirements

## Goal
Build the post-login Roommate Hub home page as a widget-based dashboard so users see household-focused tools immediately after successful login or account creation.

## Current Status (Rough Draft Implemented)
- Post-login route (`/`) now renders a roommate dashboard-style feed page.
- Users are greeted by name after login/create account.
- Dashboard includes placeholder widgets for requested features.
- Not-in-household warning now appears with large centered message and action buttons.
- Placeholder member bubbles (`P1`-`P5`, `+`) are shown in the Household Hub header.
- Placeholder routes/pages are wired for join/create household and key widgets.
- Desktop layout now uses a left main content column and right sidebar widgets.
- Chore Leaderboard includes placeholder filter controls: Weekly, All Time, and Date Range (start/end inputs).
- Household Notes widget added under Chore Leaderboard in right sidebar.

## Implemented Widgets (Draft)
- Active Chores widget (large, primary panel)
  - Purpose: Main area for active chore tracking/assignment.
  - Current state: Placeholder empty-state content only.
- Chore Leaderboard widget
  - Purpose: Rank household members by completed chores.
  - Current state: Sidebar widget with filter placeholders (Weekly/All Time/Date Range + date inputs), routes to `/leaderboard`.
- General Chat widget
  - Purpose: Minimized household-wide chat area (uncensored).
  - Current state: Clickable placeholder, routes to `/general-anonymous-vote-chatrooms`.
- Household Notes widget
  - Purpose: Shared household notes.
  - Current state: Sidebar widget with sample notes, routes to `/general-anonymous-vote-chatrooms`.
- Household Expenses widget
  - Purpose: Shared contribution requests / fundraiser-style household items.
  - Current state: Clickable placeholder, routes to `/expenses`.
- Upcoming Events widget
  - Purpose: Shared household calendar and event posting.
  - Current state: Blank placeholder; Google Calendar API not implemented.

## Files Updated for This Draft
- `templates/feed.html`
  - Replaced old social feed layout with home dashboard widget layout.
  - Added warning callout and action buttons for users not in a household.
  - Added member bubbles in Household Hub header.
  - Added clickable widget wiring to placeholder pages.
- `static/youface.css`
  - Added responsive styling for dashboard sections and widgets.
- `handlers/login.py`
  - Added placeholder routes for:
    - `/household/join`
    - `/household/create`
    - `/chores`
    - `/expenses`
    - `/general-anonymous-vote-chatrooms`
    - `/leaderboard`
    - `/events`
- `templates/placeholder.html`
  - Generic blank page template used by all placeholder routes.

## Next Build Steps
- Data model updates
  - Add household membership model and relationships.
  - Add chores, expenses, chat messages, and event schema.
- Backend routes/handlers
  - Add create/join/leave household flows.
  - Add CRUD for chores, expenses, and events.
  - Add chat post/read endpoints for household scope.
- UI behavior
  - Populate widgets with real household data.
  - Add forms/modals for creating chores, events, and expense entries.
  - Add chore completion actions and leaderboard recalculation.
- Integrations
  - Add Google Calendar API integration for Upcoming Events widget.

## Notes
This document tracks the home page feature rollout. Keep it updated each time a widget moves from placeholder to functional.
