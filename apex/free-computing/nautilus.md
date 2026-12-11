---
title: The National Research Platform, a free Kubernetes cluster
description: The National Research Platform runs Nautilus, a Kubernetes cluster with GPUs spread over more than 70 institutions, free for research and teaching at U.S. nonprofits.  How to get in, the hosted JupyterHub and models, and the rules that get people removed.
audience: student
pillars: [classroom, research]
also_reaches: [faculty, builder]
status: draft
owner: piper
checked: 2026-11-29
tags: [research-computing, kubernetes, national-cyberinfrastructure, hands-on-training]
---

# The National Research Platform, a free Kubernetes cluster

!!! abstract "In plain terms"
    The National Research Platform runs Nautilus, a free Kubernetes cluster with GPUs at more than 70 institutions, for non-commercial research and teaching at U.S. nonprofits.  You can use its JupyterHub with your institution's account and no namespace of your own.  Faculty and staff request a namespace and add their students.  Read its policies before your first job: a bare pod is destroyed after six hours, a Job that only sleeps gets its owner banned, and storage nobody reads can be purged.  It has no storage for protected data.

The National Research Platform, or NRP, is a shared research computing project funded by the U.S. National Science Foundation.  Its cluster is called Nautilus.  Nautilus is one Kubernetes cluster whose machines, GPUs and storage sit at more than 70 institutions.  Using the NRP costs nothing.

The NRP's own pages were read for this page on 2026-11-29.  Its rules and its list of hosted models change often, so check [nrp.ai](https://nrp.ai/) before you plan around a detail.

## Who can use the NRP

The NRP is for scientific and educational work at U.S. nonprofit institutions, community colleges included.  Its use must be non-commercial.

- **Faculty, staff and postdocs** can request a namespace, which is a project's own space on the cluster, and they become its administrator.
- **Students** are added to a namespace by their supervisor.  The NRP's pages say a student should have their advisor submit the request.
- **A course** gets its space by writing to the NRP's team through [nrp.ai/education](https://nrp.ai/education).

## What you can use on the NRP without your own namespace

The NRP hosts a JupyterHub that you sign in to with your institution's account, without a namespace of your own.  The NRP's JupyterHub gives each person a 5 GB home folder and shuts a notebook down an hour after the browser disconnects.

The NRP also hosts open-weight language models behind an OpenAI-compatible address, with a chat page beside it.  A token for the NRP's models needs membership in a group that has model access turned on, and each token is rate limited.  The list of models rotates.

## The first step with the NRP

1. Sign in at [nrp.ai](https://nrp.ai/) and choose your institution.
2. If your advisor or instructor has a namespace, ask them to add you.
3. If you are faculty or staff and need a namespace, request one at [get-started.nrp-nautilus.io](https://get-started.nrp-nautilus.io).
4. Work through the NRP's [getting started page](https://nrp.ai/documentation/userdocs/start/getting-started/) and its [tutorial](https://nrp.ai/documentation/userdocs/tutorial/introduction) before you run anything large.

The NRP's pages don't say how long a namespace request takes.  Its staff hold office hours every two weeks.

## The NRP's rules, which are enforced

Nautilus is shared, so the NRP removes work that holds resources without using them.  Read the NRP's [policies page](https://nrp.ai/documentation/userdocs/start/policies/) before your first job.  The rules that catch newcomers:

- **A bare pod on Nautilus is destroyed after 6 hours.**  A bare pod is also capped at 2 GPUs, 32 GB of memory and 16 cores.  Longer work runs as a Job.
- **A Job that only sleeps gets its owner banned.**  The NRP names `sleep infinity` in a Job as the offence.
- **A Deployment on Nautilus is deleted after two weeks** unless the NRP grants an exception, and a Deployment can't ask for a GPU.
- **Ask for what you use.**  A namespace whose pods use far less than they requested can be banned.
- **Nautilus storage is not an archive.**  A volume nobody has read in six months can be purged without notice.
- **Nautilus is not for protected data.**  The NRP's policies say it has no storage suitable for health records, student records or protected data of any kind.

## What the NRP is good for, and what it isn't

The NRP is a good fit for GPU jobs and notebooks with no proposal to write, for learning Kubernetes on a real cluster, and for a class that needs a JupyterHub or a model endpoint.

The NRP is a poor fit for an interactive session you want to leave open, for keeping data long term, and for anything commercial.  The NRP can also be reached through [ACCESS credits](access-credits.md), which is one more way in and not a requirement.
