"""The simulation: local rules only. Pure and seeded, so the same config gives the same data."""

from collections import Counter
from dataclasses import dataclass, field
from math import prod
from random import Random

from per_capita.chance import per_tick, shifted, ticks_per_year
from per_capita.config import Config
from per_capita.tables import Table, new_tables


@dataclass(slots=True)
class Individual:
    id: int
    parent: int | None
    background: tuple[str, ...]
    skill_potential: float
    creativity_potential: float
    skill: float
    creativity: float
    age: float
    lifetime: float
    money: float
    employer: int
    wage: float = 0.0
    dividend: float = 0.0
    spent: float = 0.0
    below_living_cost: bool = False


@dataclass(slots=True)
class Venture:
    id: int
    founder: int
    promise: float
    capital: float
    shares: dict[int, float]
    revenue: float = 0.0
    wages_paid: float = 0.0
    dividends_paid: float = 0.0


@dataclass(frozen=True, slots=True)
class Funding:
    """Where the cost of one venture would come from. `missing` above 0 means it does not start."""

    own_money: float
    own_work: float
    investor: Individual | None
    invested: float
    printed: float
    missing: float


def run(config: Config) -> dict[str, Table]:
    """Run a whole simulation and return every data point of every tick."""
    world = _World(config)
    world.record()
    for _ in range(config.years * world.ticks):
        world.step()
    return world.tables


@dataclass(slots=True)
class _World:
    config: Config
    rng: Random = field(init=False)
    ticks: int = field(init=False)
    tick: int = 0
    people: dict[int, Individual] = field(default_factory=dict)
    ventures: dict[int, Venture] = field(default_factory=dict)
    tables: dict[str, Table] = field(init=False)
    printed: float = 0.0
    deaths: int = 0
    _next_id: int = 0

    def __post_init__(self) -> None:
        config = self.config
        self.rng = self._stream("events")
        self.ticks = ticks_per_year(config.tick_length)
        self.tables = new_tables()
        for _ in range(config.population):
            id = self._new_id()
            background = tuple(
                inhibitor.name
                for inhibitor in config.inhibitors
                if self._stream("background", id, inhibitor.name).random() < inhibitor.share
            )
            person = self._spawn(id, None, background, 0.0)
            person.age = self._stream("age", id).uniform(0, config.lifetime)
            person.money = config.starting_money * self._impact(person, "starting_money")
        for _ in range(config.starting_ventures):
            owner = self.rng.choice(list(self.people))
            self._found(owner, self.rng.random(), config.starting_venture_capital, {owner: 1.0})
        for person in self.people.values():
            person.employer = self._any_venture()

    # Building blocks

    def _stream(self, *purpose: object) -> Random:
        """A random stream of its own for one purpose, so that what is drawn for one
        individual does not depend on what was drawn for anyone or anything else."""
        return Random(":".join(map(str, (self.config.seed, *purpose))))

    def _new_id(self) -> int:
        self._next_id += 1
        return self._next_id

    def _impact(self, person: Individual, target: str) -> float:
        return prod(
            inhibitor.impacts.get(target, 1.0)
            for inhibitor in self.config.inhibitors
            if inhibitor.name in person.background
        )

    def _spawn(
        self, id: int, parent: int | None, background: tuple[str, ...], money: float
    ) -> Individual:
        potential = self._stream("potential", id)
        person = Individual(
            id=id,
            parent=parent,
            background=background,
            skill_potential=potential.random(),
            creativity_potential=potential.random(),
            skill=0.0,
            creativity=0.0,
            age=0.0,
            lifetime=self.config.lifetime,
            money=money,
            employer=0,
        )
        person.skill = person.skill_potential * self._impact(person, "skill")
        person.creativity = person.creativity_potential * self._impact(person, "creativity")
        self.people[person.id] = person
        return person

    def _found(self, founder: int, promise: float, capital: float, shares: dict) -> Venture:
        venture = Venture(self._new_id(), founder, promise, capital, shares)
        self.ventures[venture.id] = venture
        return venture

    def _any_venture(self) -> int:
        return self.rng.choice(list(self.ventures))

    def _spare(self, person: Individual) -> float:
        return max(0.0, person.money - self.config.reserve_years * self.config.living_cost)

    # One tick

    def step(self) -> None:
        self.tick += 1
        self.printed = 0.0
        self._age_and_replace_the_dead()
        self._turn_ideas_into_ventures()
        self._change_jobs()
        self._pay_out(self._spend_living_cost())
        self.record()

    def _age_and_replace_the_dead(self) -> None:
        self.deaths = 0
        for person in list(self.people.values()):
            person.age += 1 / self.ticks
            if person.age >= person.lifetime:
                self._replace(person)

    def _replace(self, dead: Individual) -> None:
        """Placeholder for children and inheritance: one child takes the place of the dead,
        with their background, money and shares."""
        del self.people[dead.id]
        self.deaths += 1
        child = self._spawn(self._new_id(), dead.id, dead.background, dead.money)
        child.employer = self._any_venture()
        for venture in self.ventures.values():
            if dead.id in venture.shares:
                venture.shares[child.id] = venture.shares.pop(dead.id)

    def _spend_living_cost(self) -> float:
        cost = self.config.living_cost / self.ticks
        loss = self.config.lifetime_loss_below_living_cost / self.ticks
        total = 0.0
        for person in self.people.values():
            person.spent = min(person.money, cost)
            person.money -= person.spent
            person.below_living_cost = person.spent < cost
            if person.below_living_cost:
                person.lifetime = max(person.age, person.lifetime - loss)
            total += person.spent
        return total

    def _pay_out(self, spending: float) -> None:
        staff: dict[int, list[Individual]] = {venture: [] for venture in self.ventures}
        for person in self.people.values():
            person.wage = person.dividend = 0.0
            staff[person.employer].append(person)
        capital_rate = per_tick(self.config.capital_spend, self.ticks)
        for venture in self.ventures.values():
            employees = staff[venture.id]
            venture.revenue = spending * len(employees) / len(self.people)
            venture.wages_paid = venture.dividends_paid = 0.0
            if employees:
                self._pay_wages_and_dividends(venture, employees, capital_rate)

    def _pay_wages_and_dividends(
        self, venture: Venture, employees: list[Individual], capital_rate: float
    ) -> None:
        from_capital = venture.capital * capital_rate
        venture.capital -= from_capital
        venture.wages_paid = venture.revenue * self.config.wage_share + from_capital
        venture.dividends_paid = venture.revenue * (1 - self.config.wage_share)
        weights = [person.skill * self._impact(person, "hiring") for person in employees]
        if not sum(weights):
            weights = [1.0] * len(employees)
        for person, weight in zip(employees, weights, strict=True):
            person.wage = venture.wages_paid * weight / sum(weights)
            person.money += person.wage
        for holder, share in venture.shares.items():
            self.people[holder].dividend += venture.dividends_paid * share
            self.people[holder].money += venture.dividends_paid * share

    def _turn_ideas_into_ventures(self) -> None:
        for person in list(self.people.values()):
            chance = shifted(self.config.idea_chance, [person.creativity])
            if self.rng.random() < per_tick(chance, self.ticks):
                self._attempt(person, promise=self.rng.random())

    def _attempt(self, founder: Individual, promise: float) -> None:
        funding = self._plan_funding(founder, promise)
        venture = None
        if funding.missing <= 0:
            venture = self._start(founder, promise, funding)
        self.tables["attempts"].add(
            tick=self.tick,
            founder=founder.id,
            promise=promise,
            own_money=funding.own_money,
            own_work=funding.own_work,
            investor=funding.investor.id if funding.investor else None,
            invested=funding.invested,
            printed=funding.printed,
            started=venture is not None,
            venture=venture.id if venture else None,
        )

    def _plan_funding(self, founder: Individual, promise: float) -> Funding:
        """Own money first, then own work in free time, then an investor, then printed money."""
        missing = self.config.venture_cost
        own_money = min(self._spare(founder), missing)
        missing -= own_money
        own_work = min(self._own_work(founder), missing)
        missing -= own_work
        investor, invested = self._ask_investor(founder, promise, missing)
        missing -= invested
        printed = (
            missing if missing > 0 and self.rng.random() < self.config.printing_chance else 0.0
        )
        return Funding(own_money, own_work, investor, invested, printed, missing - printed)

    def _own_work(self, founder: Individual) -> float:
        """What the founder can create in free time: the wage beyond the living cost."""
        if founder.below_living_cost:
            return 0.0
        yearly_surplus = founder.wage * self.ticks - self.config.living_cost
        return max(0.0, yearly_surplus) * self.config.own_work_years

    def _ask_investor(
        self, founder: Individual, promise: float, missing: float
    ) -> tuple[Individual | None, float]:
        impacts = [promise, self._impact(founder, "investor_funding")]
        if missing <= 0 or self.rng.random() >= shifted(self.config.investor_chance, impacts):
            return None, 0.0
        candidates = [p for p in self.people.values() if p is not founder and self._spare(p) > 0]
        if not candidates:
            return None, 0.0
        spare = [self._spare(person) for person in candidates]
        investor = self.rng.choices(candidates, weights=spare)[0]
        return investor, min(self._spare(investor), missing)

    def _start(self, founder: Individual, promise: float, funding: Funding) -> Venture:
        cost = self.config.venture_cost
        founder.money -= funding.own_money
        shares = {}
        if funding.invested < cost:
            shares[founder.id] = (cost - funding.invested) / cost
        if funding.investor:
            funding.investor.money -= funding.invested
            shares[funding.investor.id] = funding.invested / cost
        self.printed += funding.printed
        capital = funding.own_money + funding.invested + funding.printed
        venture = self._found(founder.id, promise, capital, shares)
        founder.employer = venture.id
        return venture

    def _change_jobs(self) -> None:
        chance = per_tick(self.config.job_change_chance, self.ticks)
        for person in self.people.values():
            others = [venture for venture in self.ventures if venture != person.employer]
            if others and self.rng.random() < chance:
                person.employer = self.rng.choice(others)

    # Recording

    def record(self) -> None:
        tick = self.tick
        people, ventures = self.people.values(), self.ventures.values()
        employees = Counter(p.employer for p in people)
        self.tables["world"].add(
            tick=tick,
            year=tick / self.ticks,
            population=len(people),
            ventures=len(ventures),
            deaths=self.deaths,
            printed=self.printed,
            money_total=sum(p.money for p in people) + sum(v.capital for v in ventures),
        )
        for p in people:
            self.tables["individuals"].add(
                tick=tick,
                id=p.id,
                parent=p.parent,
                background="+".join(p.background) or None,
                age=p.age,
                lifetime=p.lifetime,
                skill_potential=p.skill_potential,
                creativity_potential=p.creativity_potential,
                skill=p.skill,
                creativity=p.creativity,
                money=p.money,
                employer=p.employer,
                wage=p.wage,
                dividend=p.dividend,
                spent=p.spent,
                below_living_cost=p.below_living_cost,
            )
        for v in ventures:
            self.tables["ventures"].add(
                tick=tick,
                id=v.id,
                founder=v.founder,
                promise=v.promise,
                capital=v.capital,
                employees=employees[v.id],
                revenue=v.revenue,
                wages_paid=v.wages_paid,
                dividends_paid=v.dividends_paid,
            )
            for holder, share in v.shares.items():
                self.tables["shares"].add(tick=tick, venture=v.id, holder=holder, share=share)
