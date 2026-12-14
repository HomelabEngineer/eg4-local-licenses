# eg4-local-licenses

[![Update lifetime supporters](https://github.com/HomelabEngineer/eg4-local-licenses/actions/workflows/lifetime.yml/badge.svg)](https://github.com/HomelabEngineer/eg4-local-licenses/actions/workflows/lifetime.yml)

This repo publishes the signed list of **lifetime supporters** of EG4 Local Control. A
GitHub Action updates it every 6 hours.

* Sponsors with a one-time sponsorship of **$100 or more** are added. Nobody is ever removed.
* Logins are stored as hashes, and the file is signed with the license private key. The
  app checks the signature, so the list can't be edited to add someone.
* Monthly sponsors aren't listed. The app checks them live on GitHub.
