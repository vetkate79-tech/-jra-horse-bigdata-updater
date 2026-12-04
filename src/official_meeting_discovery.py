"""Independent official racecard discovery. Empty discovery is unknown, not a holiday."""
from src.collect_upcoming_new_horses import HOME, ENTRY, fetch, extract_links, META, COURSE, cname_url

def official_tracks(today):
    date=today.replace("-", "")
    seeds={}
    errors=[]
    for url in (HOME, ENTRY):
        try:
            links=extract_links(fetch(url))
        except Exception as exc:
            errors.append(str(exc))
            continue
        for link in links:
            m=META.search(link)
            if m and m.group("date")==date:
                seeds[m.group("course")]=link
    if not seeds:
        raise ValueError("official racecard discovery empty; nonmeeting not established: "+str(errors))
    from concurrent.futures import ThreadPoolExecutor
    def verify(item):
        course, seed = item
        numbers=set()
        for link in extract_links(fetch(cname_url(seed)))+[seed]:
            m=META.search(link)
            if m and m.group("date")==date and m.group("course")==course:
                numbers.add(int(m.group("race")))
        if numbers!=set(range(1,13)):
            raise ValueError("official race list incomplete: "+course)
        return COURSE[course]
    with ThreadPoolExecutor(max_workers=min(4,len(seeds))) as pool:
        return set(pool.map(verify,seeds.items()))
