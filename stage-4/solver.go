// The input is one immutable plan snapshot. Release numbers are in ecosystem
// order, with consecutive global IDs for the versions of each package.
package main

import (
	"encoding/json"
	"math/bits"
	"os"
	"sort"
)

const maxPackages = 30
const words = (3000 + 63) / 64

type set [words]uint64

func (s *set) has(v int) bool { return s[v/64]&(uint64(1)<<uint(v%64)) != 0 }
func (s *set) add(v int)      { s[v/64] |= uint64(1) << uint(v%64) }
func (s *set) drop(v int)     { s[v/64] &^= uint64(1) << uint(v%64) }

type input struct {
	Packages         [][2]int
	Rules            [][5]int
	Banned           [][2]int
	Fleet            [][][4]int
	Gains            [][][2]float64
	Spans            [][][2]int
	Order, Fixed     [][3]int
	Slots            int
	Starting, Verify bool
}

type catalog struct {
	start               []int
	conflicts           []set
	required            [][]int
	shareable           []bool
	unavailable, shared set
	nwords              int
}

func build(in *input) *catalog {
	c := &catalog{start: make([]int, len(in.Packages)+1)}
	for p, row := range in.Packages {
		c.start[p+1] = c.start[p] + row[0]
		c.shareable = append(c.shareable, row[1] == 0)
	}
	size := c.start[len(in.Packages)]
	c.nwords = (size + 63) / 64
	c.conflicts = make([]set, size)
	c.required = make([][]int, size)
	for _, pair := range in.Banned {
		c.unavailable.add(c.start[pair[0]] + pair[1])
	}
	for _, r := range in.Rules {
		v, q := c.start[r[0]]+r[1], r[2]
		if q < 0 {
			c.unavailable.add(v)
			continue
		}
		c.required[v] = append(c.required[v], q)
		for w := c.start[q]; w < c.start[q+1]; w++ {
			if w-c.start[q] < r[3] || w-c.start[q] >= r[4] {
				c.conflicts[v].add(w)
				c.conflicts[w].add(v)
			}
		}
	}
	return c
}

// Only upgraded endpoints impose constraints. A currently broken edge
// between untouched packages is deliberately allowed.
type state struct {
	domain   set
	selected uint32
	versions [maxPackages]int
}
type deployment struct {
	*catalog
	packages   [][4]int
	current    state
	begin, end [maxPackages]int
	local      map[int]int
}

func (c *catalog) deploy(rows [][4]int) *deployment {
	d := &deployment{catalog: c, packages: rows, local: make(map[int]int, len(rows))}
	for j, r := range rows {
		d.local[r[0]] = j
	}
	for j, r := range rows {
		p := r[0]
		v := c.start[p] + r[1]
		d.current.versions[j] = v
		d.begin[j], d.end[j] = v+1, c.start[p+1]
		for k := v + 1; k < d.end[j]; k++ {
			if c.unavailable.has(k) {
				continue
			}
			ok := true
			for _, q := range c.required[k] {
				if _, exists := d.local[q]; !exists {
					ok = false
					break
				}
			}
			if ok {
				d.current.domain.add(k)
			}
		}
	}
	return d
}
func (d *deployment) apply(s *state, j, v int) bool {
	if s.selected&(1<<j) != 0 || !s.domain.has(v) {
		return false
	}
	bad := &d.conflicts[v]
	for i := 0; i < d.nwords; i++ {
		s.domain[i] &^= bad[i]
	}
	s.selected |= 1 << j
	s.versions[j] = v
	return true
}
func (d *deployment) cost(v int) int {
	if d.shared.has(v) {
		return 0
	}
	return 1
}

type solution struct {
	state      state
	size, cost int
}

// An incompatible installed version must move. Branch on the smallest
// such domain. Count mandatory paid slots before exploring any children.
func (d *deployment) visit(s *state, j, v, room, paid, count int, minimum bool, best *solution) {
	paid += d.cost(v)
	if paid > room || (best.size != 0 && count >= best.size) {
		return
	}
	next := *s
	if !d.apply(&next, j, v) {
		return
	}
	dep, smallest, forced, lower := -1, 3001, 0, paid
	bad := &d.conflicts[v]
	for i := range d.packages {
		if next.selected&(1<<i) != 0 {
			continue
		}
		// A previous move may also have forced this package to move.
		must := bad.has(next.versions[i])
		if !must && count > 1 {
			for m := next.selected; m != 0; m &= m - 1 {
				if d.conflicts[next.versions[bits.TrailingZeros32(m)]].has(next.versions[i]) {
					must = true
					break
				}
			}
		}
		if !must {
			continue
		}
		forced++
		if best.size != 0 && count+forced >= best.size {
			return
		}
		n, free := 0, false
		for w := d.begin[i]; w < d.end[i]; w++ {
			if next.domain.has(w) {
				n++
				free = free || d.shared.has(w)
			}
		}
		if n == 0 {
			return
		}
		if !free {
			lower++
			if lower > room {
				return
			}
		}
		if n < smallest {
			smallest = n
			dep = i
		}
	}
	if dep < 0 {
		*best = solution{next, count, paid}
		return
	}
	for w := d.begin[dep]; w < d.end[dep]; w++ {
		if next.domain.has(w) {
			d.visit(&next, dep, w, room, paid, count+1, minimum, best)
			if best.size != 0 && (!minimum || best.size == count+forced) {
				return
			}
		}
	}
}
func (d *deployment) solve(j, v, room int, minimum bool, best *solution) {
	if d.current.selected&(1<<j) == 0 && d.current.domain.has(v) {
		d.visit(&d.current, j, v, room, 0, 1, minimum, best)
	}
}

type planner struct {
	*input
	*catalog
	deps   []*deployment
	result [][3]int
}

func (p *planner) commit(i int, sol *solution) {
	d := p.deps[i]
	p.Slots -= sol.cost
	for m := sol.state.selected &^ d.current.selected; m != 0; m &= m - 1 {
		j := bits.TrailingZeros32(m)
		q, v := d.packages[j][0], sol.state.versions[j]
		if p.shareable[q] {
			p.shared.add(v)
		}
		p.result = append(p.result, [3]int{i, q, v - p.start[q]})
	}
	d.current = sol.state
}

type member struct{ i, j int }
type group struct {
	q, v, owner int
	benefit     float64
	members     []member
}

func (p *planner) improve() {
	groups := map[[2]int]*group{}
	for i, d := range p.deps {
		for j, r := range d.packages {
			q := r[0]
			owner := -1
			if !p.shareable[q] {
				owner = i
			}
			for _, gain := range p.Gains[r[2]] {
				if gain[0] <= 0 {
					continue
				}
				v := p.start[q] + int(gain[1])
				var sol solution
				d.solve(j, v, min(3, p.Slots), false, &sol)
				if sol.size == 0 {
					continue
				}
				key := [2]int{v, owner}
				g := groups[key]
				if g == nil {
					g = &group{q: q, v: v, owner: owner}
					groups[key] = g
				}
				g.benefit += gain[0] * float64(r[3]) / float64(sol.size)
				g.members = append(g.members, member{i, j})
			}
		}
	}
	order := make([]*group, 0, len(groups))
	for _, g := range groups {
		order = append(order, g)
	}
	sort.Slice(order, func(i, j int) bool {
		a, b := order[i], order[j]
		if a.benefit != b.benefit {
			return a.benefit > b.benefit
		}
		if a.q != b.q {
			return a.q < b.q
		}
		if a.v != b.v {
			return a.v > b.v
		}
		return a.owner < b.owner
	})
	for _, g := range order {
		if p.Slots == 0 && !p.shared.has(g.v) {
			continue
		}
		for _, m := range g.members {
			var sol solution
			p.deps[m.i].solve(m.j, g.v, min(3, p.Slots), false, &sol)
			if sol.size != 0 {
				p.commit(m.i, &sol)
			}
		}
	}
}

// A failed extension stays impossible as other moves are committed:
// otherwise their union would have been a witness at the earlier step.
func (p *planner) complete() bool {
	for i, d := range p.deps {
		for j, r := range d.packages {
			if p.Slots == 0 {
				return true
			}
			if d.current.selected&(1<<j) != 0 {
				continue
			}
			for _, gain := range p.Gains[r[2]] {
				var sol solution
				d.solve(j, p.start[r[0]]+int(gain[1]), p.Slots, false, &sol)
				if sol.size != 0 {
					if p.Verify {
						return false
					}
					p.commit(i, &sol)
					break
				}
			}
		}
	}
	return true
}

func (p *planner) try(row [3]int, single bool) bool {
	i, j := row[0], row[1]
	d := p.deps[i]
	if d.current.selected&(1<<j) != 0 {
		return false
	}
	q := d.packages[j][0]
	spans := p.Spans[row[2]]
	var best solution
	for v := d.begin[j]; v < d.end[j]; v++ {
		if !d.current.domain.has(v) || d.cost(v) > p.Slots {
			continue
		}
		pos := v - p.start[q]
		for len(spans) > 0 && pos >= spans[0][1] {
			spans = spans[1:]
		}
		if len(spans) > 0 && pos >= spans[0][0] {
			continue
		}
		if single {
			bad := &d.conflicts[v]
			ok := true
			for t := range d.packages {
				if bad.has(d.current.versions[t]) {
					ok = false
					break
				}
			}
			if !ok {
				continue
			}
			best = solution{d.current, 1, d.cost(v)}
			d.apply(&best.state, j, v)
			break
		}
		d.solve(j, v, p.Slots, true, &best)
		if best.size == 2 {
			break
		}
	}
	if best.size == 0 {
		return false
	}
	p.commit(i, &best)
	return true
}

func (p *planner) starting() {
	dirty := make([]bool, len(p.deps))
	for i := range dirty {
		dirty[i] = true
	}
	cursor := 0
	for {
		// A deployment with no local changes cannot acquire new fitting
		// single moves: sharing a newly paid slot costs that same slot.
		next := make([]bool, len(dirty))
		changed := false
		for _, row := range p.Order {
			if dirty[row[0]] && p.try(row, true) {
				next[row[0]] = true
				changed = true
			}
		}
		dirty = next
		if changed {
			continue
		}
		for cursor < len(p.Order) {
			row := p.Order[cursor]
			cursor++
			if p.try(row, false) {
				dirty[row[0]] = true
				changed = true
				break
			}
		}
		if !changed {
			return
		}
	}
}
func (p *planner) run() bool {
	for _, rows := range p.Fleet {
		p.deps = append(p.deps, p.deploy(rows))
	}
	if p.Verify {
		for _, r := range p.Fixed {
			d := p.deps[r[0]]
			j, v := d.local[r[1]], p.start[r[1]]+r[2]
			if !d.apply(&d.current, j, v) {
				return false
			}
			p.Slots -= d.cost(v)
			if p.shareable[r[1]] {
				p.shared.add(v)
			}
		}
		for _, d := range p.deps {
			for m := d.current.selected; m != 0; m &= m - 1 {
				bad := &p.conflicts[d.current.versions[bits.TrailingZeros32(m)]]
				for j := range d.packages {
					if bad.has(d.current.versions[j]) {
						return false
					}
				}
			}
		}
	} else if p.Starting {
		p.starting()
		return true
	} else {
		p.improve()
	}
	return p.complete()
}
func main() {
	var in input
	if err := json.NewDecoder(os.Stdin).Decode(&in); err != nil {
		panic(err)
	}
	p := planner{input: &in, catalog: build(&in), result: make([][3]int, 0)}
	if !p.run() {
		p.result = nil
	}
	if err := json.NewEncoder(os.Stdout).Encode(p.result); err != nil {
		panic(err)
	}
}
