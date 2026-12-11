---
title: What happens when students are added to a course?
description: An instructor pastes a class list, sees what would change, and says yes.  The four things each student then gets, and why the instructor has nothing to hand out.
audience: faculty
pillars: [classroom]
also_reaches: [student, builder]
status: proposed
owner: piper
hide: [toc]
tags: [access-control, rbac, sso, metering, attribution, secrets-management]
tethered_to:
  - docs/maps/adding-students.yaml
  - docs/maps.py
  - registrar/server.py
  - apex/teaching-a-course.md
  - apex/building-with-code/your-key.md
---

# What happens when students are added to a course?

!!! abstract "In plain terms"
    When you paste your class list to the Instructor Guide in the {{PLATFORM}} chat, nothing changes until you approve the additions and removals it shows you.  Then each student gets a line on the roster, an account with the member role in your course, and a key with its own spending limit, stored in the vault.  Students fetch their key from the Coder Guide, so you have nothing to hand out.  Removing a student revokes their key, and a pasted list is treated as the whole list.

You paste your class list to the Instructor Guide in the {{PLATFORM}} chat.  The guide shows what would change, who would be added and who would be removed, and waits for your yes.  Pasting a list changes nothing on its own.  The picture shows what the course service makes for each student once you agree.

<!-- map: adding-students -->

## The four things each student gets

**A line on the roster.**  The student's email address is added to your course's record.  The roster is what every other step reads.

**An account and a place in the class.**  The platform makes the student an account before they ever sign in, and gives it the member role for your course.  The first time they sign in with their campus account, they are linked to that account and your course opens for them.  A student enrolled in two courses gets in to both, and to no course that has not added them.

**A key of their own.**  The meter is given a key in the student's name, counted against your course's budget and with a limit of its own.  One student cannot spend the whole course's budget.

**That key, kept in the vault.**  The key is stored for the student to fetch.  They get it by asking the Coder Guide in the {{PLATFORM}} chat, so you have nothing to hand out and nothing to keep track of.

## Taking someone off

Removing a student is the same path in reverse.  The guide shows the removal before it happens, and it says that the student's key will be revoked.  [Teaching a course](../teaching-a-course.md) has the details, including why a pasted list is treated as the whole list.
