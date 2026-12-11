---
title: How does {{PLATFORM}} know who I am?
description: What happens when you sign in, where your password goes and does not go, what the platform keeps, and why a student from another institution can sign in with their own campus account.
audience: student
pillars: [classroom]
also_reaches: [faculty, builder]
status: proposed
owner: piper
hide: [toc]
tags: [sso, identity-broker, globus, access-control, data-inventory]
tethered_to:
  - docs/maps/signing-in.yaml
  - docs/maps.py
  - keycloak/realm-classroom.json
  - apex/privacy.md
  - apex/your-data/who-can-see-it.md
---

# How does {{PLATFORM}} know who I am?

!!! abstract "In plain terms"
    You sign in with your campus SSO and type your password only at your own institution.  On a deployment that uses Globus, Globus finds your campus and tells the platform who you are, so students from other institutions sign in with their own campus account.  The platform keeps your name, email address, username and an account identifier, never your password.  Signing in doesn't put you in a course: a course opens only when its roster names your email address, so ask your instructor if one is missing.

You sign in with your campus SSO, the same sign-in page you use for everything else at your institution.  The picture follows one sign-in out to your campus and back.  It describes a deployment that reaches campuses through Globus.

<!-- map: signing-in -->

## What each step does

**The platform's own sign-in does not check your password.**  It hands you on, and when you come back it knows two things: who you are, and which courses' rosters name you.  It keeps your name, your email address, your username and an identifier for your account.

**Globus finds your campus.**  Globus is a service research institutions already use to recognise each other's people.  It asks which institution you belong to and sends you to that institution's own sign-in page.  It is used here only to sign you in.

**Your campus checks your password.**  You type your password at your own institution and nowhere else.  Your campus tells Globus who you are, and Globus tells the platform.  The platform never receives your password.

## Why a student from another institution can sign in

Because Globus works with many campuses, the platform does not need an account system of its own for visitors.  A student at another institution signs in with their own campus's SSO, and an instructor adds them to a roster by their email address like anyone else.  A course can be offered to people at more than one institution without anyone being issued a new password.

## What decides which courses open

Signing in proves who you are.  It does not put you in a course.  A course opens for you when its roster names your email address, and [Adding students](adding-students.md) shows how a name gets there.  If you sign in to a course that has not added you, the page says so and tells you to ask your instructor.
