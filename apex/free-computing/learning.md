---
title: Free places to learn Docker, Kubernetes, Linux and clusters
description: Where to practice containers, Kubernetes, the command line and cluster computing without paying, starting today.  Which sites still work, which have shut down, and what each one gives you in the first hour.
audience: student
pillars: [classroom, research]
also_reaches: [faculty, builder]
status: draft
owner: piper
checked: 2026-11-29
tags: [hands-on-training, kubernetes, bare-metal, research-computing]
---

# Free places to learn Docker, Kubernetes, Linux and clusters

!!! abstract "In plain terms"
    You can start practicing Docker, Kubernetes, the command line, Git and cluster computing today, for free and with no proposal.  Play with Docker and Play with Kubernetes have shut down, so use Docker Learn and Killercoda.  Docker or minikube on your own laptop teaches most of the rest, and Software Carpentry and HPC Carpentry cover the shell, Git and clusters.  Student cloud credits are enough to learn on, and some accounts charge real money once the credit is gone.

Every resource on this page is free to start with and needs no proposal.  Each resource's own pages were read on 2026-11-29.  Free offers are withdrawn without much notice, so if a site on this page asks you for money, it has changed since then.

## Where to start, by what you want to learn

| You want to learn | Start with | Then |
|---|---|---|
| The command line | Software Carpentry's Unix Shell lesson | Cornell Virtual Workshop's Linux roadmap |
| Git | Software Carpentry's Git lesson | Your own repository |
| Docker | Docker Learn, then Docker on your own laptop | A small project of your own in a container |
| Kubernetes | Killercoda's playground | minikube on your laptop, then the National Research Platform |
| Using a cluster | HPC Carpentry's introduction | An ACCESS Explore project |
| Real servers | A class or advisor's project on CloudLab or Chameleon | |

## Two playgrounds that have shut down

Play with Docker and Play with Kubernetes were free browser playgrounds that many tutorials still link to.  Both sites carry a notice that they are unavailable from March 1, 2026.  Use Docker Learn and Killercoda in their place.

## Docker

Docker Learn, at [docs.docker.com/learn](https://docs.docker.com/learn/), is Docker's own set of short guides.  The first Docker Learn guide, "Run your first container", takes about twenty minutes.  The terminals on Docker Learn's pages are simulated and nothing really runs, so Docker Learn teaches the commands and not the experience.

To run containers for real, install Docker Desktop or Docker Engine on your own computer.  Docker on a laptop costs nothing for learning, and is the same tool a server runs.

## Kubernetes

Killercoda, at [killercoda.com](https://killercoda.com/), gives you a real Kubernetes cluster in a browser tab.  Killercoda's free membership lets you use its scenarios and playgrounds as often as you like.  A free Killercoda session lasts one hour, and then the environment is deleted.  Killercoda is the online playground the Kubernetes project's own site names.

The official Kubernetes tutorials, at [kubernetes.io/docs/tutorials](https://kubernetes.io/docs/tutorials/), teach the concepts in order.  The Kubernetes tutorials expect you to bring a cluster, and a laptop can be one:

- **minikube** runs one small Kubernetes cluster on a laptop, and the official tutorials assume it.  Pick minikube first.  It needs 2 CPUs, 2 GB of free memory and 20 GB of disk.

For Kubernetes on a real shared cluster with GPUs, see [the National Research Platform](nautilus.md).

## The command line, Git and clusters

Software Carpentry, at [software-carpentry.org/lessons](https://software-carpentry.org/lessons/), publishes free lessons on the Unix shell, Git, Python and R.  Software Carpentry's lessons are open web pages written for people starting from nothing, and you work through them on your own computer.

HPC Carpentry, at [hpc-carpentry.org](https://www.hpc-carpentry.org/), teaches how to use a cluster: logging in, moving files, and submitting jobs to a scheduler.  HPC Carpentry's lessons are free to read.  HPC Carpentry expects you to know the shell first and to have a cluster to log in to, which your campus or an [ACCESS project](access-credits.md) can supply.

The Cornell Virtual Workshop, at [cvw.cac.cornell.edu](https://cvw.cac.cornell.edu/), has self-paced topics from an introduction to Linux through parallel programming, schedulers, GPUs and containers.  The Cornell Virtual Workshop's pages open without an account.

## Real servers

Learning to install and repair a real server takes a real server.  [CloudLab and Chameleon](testbeds.md) lend them out for free, through a project that an instructor or advisor opens.  A spare computer at home with k3s on it teaches most of the same lessons.

## Cloud credits for students

Cloud companies give students small credits.  These offers are enough to learn on and too small for research.  A cloud account can also charge real money once its credit is gone, so read what happens at the end before you sign up.

- **Azure for Students** gives a $100 credit for twelve months to full-time university students, with a school email and no credit card.  When the Azure for Students credit runs out, the account is disabled unless you choose to start paying.
- **The GitHub Student Developer Pack** is a bundle of offers for verified students aged 13 and over, among them GitHub Codespaces and an Azure credit.  You prove enrollment with a school email or a document.
- **AWS Educate** is free self-paced lessons and labs for anyone 13 and over, with no credit card.  AWS Educate gives no spending credit.
- **Google Cloud** gives students credits for its hands-on labs, and gives course credits through an instructor who applies.

Research credit programs from the same companies are for faculty and graduate students with a described project, and take months.  For research computing, the national programs on [the other pages in this section](index.md) give far more.

## In more depth

??? info "kind, k3s and k3d: other ways to run Kubernetes yourself"
    - **kind** runs a Kubernetes cluster inside Docker containers.  Pick kind when Docker is already installed and you want clusters you can throw away quickly.
    - **k3s** is a small full Kubernetes for a real Linux machine.  Pick k3s to build a cluster on a spare computer or a virtual machine.
    - **k3d** runs k3s inside Docker.  Pick k3d for k3s on a laptop.

??? info "Training from the national centers"
    The national computing centers publish their training, and most of it can be watched without an account on their machines.

    - **NERSC** posts recordings of most past trainings on its YouTube channel, and has a beginner's guide on its [training page](https://www.nersc.gov/users/training).
    - **Oak Ridge** keeps a public [archive of past training](https://docs.olcf.ornl.gov/training/training_archive.html) with recordings and slides, and runs a hands-on crash course for newcomers that a group can ask for.
    - **TACC** posts short videos, starting with how to connect.  TACC's week-long Institutes in Austin are in person and charge a fee.
    - **Argonne** runs a student series on AI for science on supercomputers, with its materials public on GitHub.
    - **The OSG School** is a free week each summer on running thousands of jobs.  [The Open Science Pool](ospool.md) page has the dates.
    - **ACCESS** lists free events from all of these on [one calendar](https://support.access-ci.org/events).
