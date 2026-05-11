# Publishing Guide: Get Project Armour Online

*Goal: a public GitHub repo and a live landing page URL in under 60 minutes. Zero spend. No prior Git experience required.*

---

## Why this matters before posting on LinkedIn

The LinkedIn post and every cold email say things like *"the v0.4 evaluation and whitepaper are public"* and *"link in the first comment."* Right now nothing is actually public. If you post tonight and someone clicks, they hit a dead URL and your launch credibility collapses on the first contact.

So we do this first, then post.

You will end up with:
- A public GitHub repo at `https://github.com/<your-username>/project-armour` containing the code, the whitepaper, the PDFs, and the distribution kit.
- A public landing page at one of:
  - `https://<your-username>.github.io/project-armour/distribution/02_landing_page.html` (free, via GitHub Pages), or
  - `https://project-armour.netlify.app` (free, via Netlify Drop, faster to set up).

Either works. I recommend doing GitHub first (it is where the credibility lives), and adding Netlify later if you want a cleaner domain.

---

## Pre-flight checklist

Before you start, confirm:

- [ ] You have a GitHub account. If not, sign up at https://github.com/signup. Free.
- [ ] Your `.env` file is *not* about to be committed. The `.gitignore` I added covers it. Do not edit the `.gitignore` to remove `.env`. If you ever accidentally push your API keys, rotate them immediately at https://platform.openai.com/api-keys and https://console.anthropic.com/settings/keys.
- [ ] You have at least 200MB of git LFS quota free if you plan to push the full `batch_results_v2/` evidence folder. If you do not, see the "Trimming the repo" section below.

---

## Option A: GitHub Desktop (recommended if you have not used Git before)

GitHub Desktop is a free app that handles the git plumbing through a normal interface. No terminal required.

### Step 1: Install

1. Download GitHub Desktop from https://desktop.github.com.
2. Open it and sign in with your GitHub account.

### Step 2: Add Project Armour as a local repository

1. Top menu: **File → Add local repository**.
2. Choose folder: `C:\Users\cam32\OneDrive\Documents\New Files\Project Armour`.
3. It will say "This directory does not appear to be a Git repository." Click the **create a repository** link in that message.
4. In the dialog:
   - Name: `project-armour`
   - Local path: leave as-is.
   - Initialise with README: **uncheck** (we already have one).
   - Git ignore: **None** (we already have one).
   - License: **None** (we already have one).
5. Click **Create repository**.

### Step 3: First commit

1. In the left panel, you will now see every file in the project listed as changed.
2. Check carefully that `.env` is *not* in the list. It should not be: the `.gitignore` excludes it. If you see it, stop and tell me.
3. At the bottom-left, type a commit message: `Initial public release: Project Armour v0.4 evaluation and audit pipeline`.
4. Optionally add a description below.
5. Click **Commit to main**.

### Step 4: Publish to GitHub

1. Top of the window: blue **Publish repository** button.
2. In the dialog:
   - Name: `project-armour`
   - Description: `Deterministic verification layer for AI-generated financial analysis. No generative AI in the audit loop.`
   - **Uncheck** "Keep this code private". You want it public.
3. Click **Publish repository**.

That is it. Within ~60 seconds your code is live at `https://github.com/<your-username>/project-armour`.

### Step 5: Enable GitHub Pages for the landing page

1. Open your repo in a browser: `https://github.com/<your-username>/project-armour`.
2. Settings tab (top-right of the repo).
3. Left sidebar: **Pages**.
4. Under "Build and deployment":
   - Source: **Deploy from a branch**.
   - Branch: **main** / **/(root)**.
5. Click **Save**.
6. Wait 1 to 3 minutes. Refresh. The page will show a green banner with the URL: `https://<your-username>.github.io/project-armour/`.

Your landing page is now live at:
`https://<your-username>.github.io/project-armour/distribution/02_landing_page.html`

---

## Option B: Command line (faster if you know what you are doing)

```powershell
cd "C:\Users\cam32\OneDrive\Documents\New Files\Project Armour"

# Verify .gitignore is in place and .env will be excluded
type .gitignore | findstr ".env"
# Should output: .env

# Initialise repo
git init -b main
git add .
git status | findstr ".env"
# Should produce no output. If it produces output, .env is about to be committed. STOP.

git commit -m "Initial public release: Project Armour v0.4 evaluation and audit pipeline"

# Create the repo on GitHub via the gh CLI (install from https://cli.github.com if needed)
gh repo create project-armour --public --source=. --remote=origin --description "Deterministic verification layer for AI-generated financial analysis."

git push -u origin main
```

Then enable GitHub Pages from the web interface as in Option A Step 5.

---

## Step 6: Get a cleaner URL with Netlify (optional, 60 seconds)

If you want a shorter URL like `project-armour.netlify.app` instead of the GitHub Pages one:

1. Go to https://app.netlify.com/drop.
2. Drag and drop the *single* file `distribution/02_landing_page.html` from File Explorer onto the page.
3. Netlify creates a public URL instantly. You can rename the site under Site settings: change "Site name" to `project-armour`.
4. Your landing page is now at `https://project-armour.netlify.app`.

Note that the Netlify version is a standalone single file: it will not show the rest of the repo. The "Read whitepaper" links inside the page point at the GitHub repo, so the two need to coexist.

---

## Step 7: Update every reference to the public URLs

Now that you have the URLs, replace the placeholders in the distribution kit:

| File | Find | Replace with |
|---|---|---|
| `distribution/01_linkedin_launch.md` | `[your landing page URL]` and `[landing page URL]` | Your Netlify or GitHub Pages URL |
| `distribution/03_cold_email_templates.md` | `[link to landing page]` | Same |
| `distribution/02_landing_page.html` | `WHITEPAPER.md` and `Project_Armour_Whitepaper.pdf` href values | The full GitHub URL: `https://github.com/<your-username>/project-armour/blob/main/WHITEPAPER.md` and the raw PDF URL |
| `CITATION.cff` | `<your-username>` (appears twice) | Your GitHub username |
| `README.md` | `<your-username>` (appears in clone command and contact section) | Your GitHub username |

After making the edits, commit and push again (in GitHub Desktop: type a message, **Commit to main**, then **Push origin**; on the command line: `git add . && git commit -m "Wire up public URLs" && git push`).

---

## Step 8: Verification checklist before going live on LinkedIn

Run through this in order. Do not skip.

- [ ] Visit `https://github.com/<your-username>/project-armour` in an incognito window. The README renders. The badges show. The headline results table is visible without scrolling.
- [ ] Visit your landing page URL in an incognito window. It loads on the first try. The headline reads, the table reads, the buttons at the bottom go somewhere real.
- [ ] Click the "Read the whitepaper" button on the landing page. It opens the whitepaper.
- [ ] Click the "Download PDF" button. It downloads.
- [ ] Click the "Book a 15-minute walkthrough" button. Your email client opens with a pre-filled subject line.
- [ ] In the GitHub repo, open `.env` from the web UI. It should not exist. If it does, your API keys are exposed. Rotate them immediately and remove the file from history.
- [ ] In the repo, search the codebase for `sk-` (the prefix of both OpenAI and Anthropic keys): GitHub repo → press `t` → type `sk-`. If anything matches, you have leaked a key. Rotate immediately.
- [ ] Open `CITATION.cff` in the repo. GitHub shows a **"Cite this repository"** button in the right sidebar. Click it; the citation renders. (If the button does not appear, the YAML is malformed: tell me and I will fix.)

Only when all of the above pass, you are ready to post.

---

## Step 9: Post on LinkedIn

Follow `distribution/00_START_HERE.md`. The launch post is in `distribution/01_linkedin_launch.md`. Post the URL in the first comment immediately after the post itself.

---

## Trimming the repo (only if size is a problem)

Default behaviour: the `.gitignore` keeps `batch_results_v2/` *in* the public repo, because it is the evidence that backs every claim in the whitepaper. That folder is several megabytes but well under GitHub's 1GB soft limit.

If you change your mind and want to keep the raw results private:

1. Edit `.gitignore` and uncomment the lines:
   ```
   batch_results/
   batch_results_v2/
   ```
2. Run `git rm -r --cached batch_results batch_results_v2` (or unstage them in GitHub Desktop).
3. Commit and push.

The whitepaper will then describe the methodology, but readers cannot inspect the raw outputs. That is a credibility trade. My recommendation is to leave them in: making the evidence inspectable is half of why "no LLM in the audit loop" actually lands with a sceptical compliance audience.

---

## If something goes wrong

| Symptom | Likely cause and fix |
|---|---|
| GitHub Desktop says "publish failed: repository already exists" | You have a repo with this name already. Either rename the local repo or delete the existing one on github.com. |
| `.env` shows up in the file list before first commit | Your `.gitignore` is not being read. Check that the file is named exactly `.gitignore` (with the leading dot), and is in the repo root, not in a subfolder. |
| GitHub Pages site shows 404 | Pages takes 1 to 3 minutes after enabling. If still 404 after five minutes, verify in Settings → Pages that the source is set to "Deploy from a branch", branch `main`, folder `/ (root)`. |
| Push fails with authentication error | GitHub no longer accepts passwords for git operations. In GitHub Desktop this is handled automatically. On the command line, use `gh auth login` or generate a personal access token at https://github.com/settings/tokens. |
| Whitepaper PDF does not render in GitHub | GitHub renders PDFs inline when opened directly. Confirm the file size is under 100MB. |
| The Pages site's CSS looks broken | The landing page is a single self-contained file with inline CSS, so this should not happen. If it does, screenshot and send to me. |

---

## What you have once this is done

- A public, citable GitHub repository with code, paper, evidence, and license.
- A public landing page URL that any LinkedIn click can reach.
- Every claim in the LinkedIn post and the cold-email templates becomes literally true.
- A canonical citation reference for anyone who wants to discuss Project Armour in their own writing.

That is the foundation. Everything from this point forwards is *distribution*: people, posts, replies, meetings. Same playbook as `00_START_HERE.md`, but now with working links.
