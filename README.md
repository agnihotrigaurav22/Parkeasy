# ParkEasy

Pick the exact parking bay you want, watch the meter while you're parked, and pay when you leave. Managers see every car in every car park.

**Try it: https://parkeasy-gaurav.vercel.app** (one click signs you in as a driver or the manager)

![The home page, a car park seen from above with cars driving in and out](docs/home.jpg)

## What you can do

**As a driver**, choose a car park, pick an empty bay on the plan and drive in. The cost counts up live until you pay and leave.

![A driver parked in bay 15 with the running cost](docs/driver.jpg)

**As the manager**, see how full each car park is, who is in which bay, and what was taken over the last 14 days. Add, resize or remove car parks. A bay with a car in it can't be removed.

![The manager's view of four car parks](docs/manager.jpg)

It works on a phone too.

<img src="docs/phone.jpg" alt="The home page on a phone" width="280">

## How it is built

Python, Flask and SQLite, with plain HTML, CSS and JavaScript. The car park is drawn by [`static/js/lot.js`](static/js/lot.js) with no libraries.

Two things worth reading in the code:

- **No double booking.** A bay is taken with one `UPDATE ... WHERE status = 'A'`, so if two people choose the same bay at the same moment, only one gets it ([`models.py`](models.py)).
- **A private demo with no database server.** Every visitor to the live demo gets their own sample data. Their changes travel in a signed cookie, so any server can rebuild exactly what they saw ([`sandbox.py`](sandbox.py)). It resets after a day.

## Run it yourself

```bash
git clone https://github.com/agnihotrigaurav22/Parkeasy.git
cd Parkeasy
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
flask run
```

Open http://127.0.0.1:5000. The first run creates a database full of made-up data.

| Setting | What it does |
| --- | --- |
| `SECRET_KEY` | Keeps people signed in after a restart |
| `ADMIN_PASSWORD` | Lets `admin` sign in with a password. Set it before the first run |
| `SANDBOX=1` | Gives every visitor their own data, as on the live demo |

The typeface is Overpass, under the SIL Open Font License.
