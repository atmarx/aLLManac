---
title: Testbeds, for real servers you can rebuild
description: Chameleon, CloudLab, FABRIC and Jetstream2 lend out real machines, networks and virtual machines for research and teaching in the United States.  What each is for, who has to open the project, and how a class gets on.
audience: student
pillars: [classroom, research]
also_reaches: [faculty, builder]
status: draft
owner: piper
checked: 2026-11-29
tags: [research-computing, testbed, bare-metal, hands-on-training]
---

# Testbeds, for real servers you can rebuild

!!! abstract "In plain terms"
    Testbeds funded by the National Science Foundation lend out real servers, networks and virtual machines for free, so you can install a system, break it and start again.  Chameleon reserves a whole server by the hour, CloudLab wires several together for labs, FABRIC is for networking research, and Jetstream2 runs virtual machines through ACCESS.  On Chameleon, CloudLab and FABRIC, a faculty or senior staff member opens the project and adds students, so a student starts by asking an instructor or advisor.

A testbed lends you machines to experiment on, with full control.  On a testbed you can install an operating system on a real server, break it, and start again.  The National Science Foundation funds several testbeds for research and teaching, and none of them charges money.

Each testbed's own pages were read for this page on 2026-11-29.

On Chameleon, CloudLab and FABRIC, a faculty member or senior staff member opens the project and adds students to it, and a student can't open one alone.  Jetstream2 follows the ACCESS rules, which let a graduate student lead a small project with an advisor's letter.  If you are a student, ask your instructor or advisor, and bring them this page.

## Which testbed fits

| Testbed | What you get | Good for |
|---|---|---|
| Chameleon | A whole physical server, reserved by the hour | Operating systems, cloud and systems experiments |
| CloudLab | Several physical servers wired together | Distributed systems and course labs on real hardware |
| FABRIC | Machines joined by fast programmable network links | Networking research |
| Jetstream2 | Virtual machines in a cloud, some with GPUs | Research servers, class environments, science gateways |

## Chameleon, bare metal by the hour

Chameleon is a testbed of more than 400 physical servers at sites in Chicago, Texas and Colorado.  On Chameleon you reserve a server, install any system image on it, and have full control until the reservation ends.

A Chameleon project is led by faculty or research staff.  Chameleon's pages say a student, a PhD student or a postdoc included, is not eligible to lead one, and the advisor requests the project and adds the student.  A new Chameleon project gets 20,000 service units for six months, where one service unit is one server for one hour.  Chameleon usually approves a project within one business day.

A Chameleon reservation on a physical server lasts up to seven days.  For teaching, Chameleon also offers ordinary virtual machines, and its [education page](https://chameleoncloud.org/education/) shares course labs other instructors wrote.  Start at [chameleoncloud.org](https://www.chameleoncloud.org).

## CloudLab, several servers at once

CloudLab is a testbed of almost 1,000 machines in Utah, Wisconsin and South Carolina.  A CloudLab experiment starts from a profile, which describes the machines and how they are wired, and gives you root on every one of them.

A CloudLab project is led by faculty or senior research staff, and CloudLab's review of a new project can take a few days.  CloudLab's pages say students should not apply for their own projects.  Registering costs nothing.

CloudLab documents a path for courses.  The instructor or a teaching assistant applies, marks the project as a class, links the syllabus, and opens a new project each term.  A CloudLab experiment expires after a few hours unless extended, and its disks are wiped when it ends, so CloudLab is for labs and not for anything that has to stay up.  See CloudLab's [chapter on classes](https://docs.cloudlab.us/classes.html).

## FABRIC, for networking research

FABRIC is a networking testbed.  FABRIC's sites across the United States, and a few abroad, are joined by fast links that an experiment can program.  FABRIC is the place for work on network protocols and architectures, and it is not a general-purpose cluster.

You sign in to FABRIC with your university account.  A FABRIC account can do nothing until it belongs to a project, and projects are led by U.S. faculty or senior technical staff.  FABRIC's pages say project leads are not students and usually not postdocs or lecturers.  For a course, FABRIC asks the instructor to make a separate project and remove the students at the end of the term.  Start at [portal.fabric-testbed.net](https://portal.fabric-testbed.net/).

## Jetstream2, virtual machines through ACCESS

Jetstream2 is a cloud run by Indiana University for U.S. researchers and teachers.  On Jetstream2 you start virtual machines, some with GPUs, and keep them running as long as your project has credits.

Jetstream2 is reached through ACCESS, so a graduate student can lead a small project with an advisor's letter.  [ACCESS credits and the clusters that take them](access-credits.md) gives the steps.  Jetstream2 has no trial account apart from that.

Jetstream2 suits a research server, a workshop or a class, and the back end of a web tool a lab offers to others.  Jetstream2 is a poor fit for large batch computing, which belongs on a cluster.  Its documentation has a [classroom walkthrough](https://docs.jetstream-cloud.org/tutorial/classroom/workflow/).
