"""
core/pathfinding.py
A* tim duong tren ma tran cua core.map.Maps (0 = di duoc, 1 = vat can).
Tra ve list cac node (row, col) tu start den goal (bao gom ca 2 dau), hoac
None neu khong co duong di.

Sau khi co list node, dung pathToActions() de doi sang list hanh dong
("forward"/"left"/"right") dua tren heading hien tai cua robot - day la
buoc "Xac dinh buoc di chuyen" trong flowchart, thuc hien o phia desktop
truoc khi gui tung lenh "maze_step" qua WebSocket.
"""
import heapq


def _heuristic(a, b):
    # Manhattan distance, phu hop di chuyen 4 huong tren luoi
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def astar(maps, start, goal):
    """
    maps: instance cua core.map.Maps (dung maps.map va maps.neighbors4)
    start, goal: tuple (row, col)
    Tra ve list[(row,col)] tu start->goal hoac None neu khong co duong di.
    """
    grid = maps.map
    if grid[start[0]][start[1]] != 0 or grid[goal[0]][goal[1]] != 0:
        return None
    if start == goal:
        return [start]

    open_heap = []
    counter = 0
    heapq.heappush(open_heap, (0, counter, start))
    came_from = {}
    g_score = {start: 0}
    closed = set()

    while open_heap:
        _, _, current = heapq.heappop(open_heap)
        if current in closed:
            continue
        if current == goal:
            return _reconstruct_path(came_from, current)
        closed.add(current)

        for neighbor in maps.neighbors4(*current):
            if grid[neighbor[0]][neighbor[1]] != 0:
                continue
            if neighbor in closed:
                continue
            tentative_g = g_score[current] + 1
            if tentative_g < g_score.get(neighbor, float("inf")):
                g_score[neighbor] = tentative_g
                came_from[neighbor] = current
                f_score = tentative_g + _heuristic(neighbor, goal)
                counter += 1
                heapq.heappush(open_heap, (f_score, counter, neighbor))

    return None  # khong co duong di


def _reconstruct_path(came_from, current):
    path = [current]
    while current in came_from:
        current = came_from[current]
        path.append(current)
    path.reverse()
    return path


# Heading kieu sim dung xuyen suot du an (giong dung amr.py/sensor.py goc):
# do he toa do pixel co y huong xuong nhung turn2pixel dao row (y = height -
# row*dist), nen row TANG lai ung voi pixel y GIAM (di LEN man hinh).
#   heading=0   -> (drow=0,  dcol=+1)  di PHAI
#   heading=90  -> (drow=-1, dcol=0)   di LEN (row giam)
#   heading=180 -> (drow=0,  dcol=-1)  di TRAI
#   heading=270 -> (drow=+1, dcol=0)   di XUONG (row tang)
_DELTA_TO_HEADING = {
    (0, 1): 0,
    (-1, 0): 90,
    (0, -1): 180,
    (1, 0): 270,
}


def pathToActions(path, initial_heading=90):
    """
    Doi list node (row,col) thanh list hanh dong tuong doi voi robot:
    'forward' | 'left' | 'right' | 'backward' (quay 180).
    Dung de robot khong can biet toa do tuyet doi, chi can quay/di theo
    huong tuong doi - giong dung cach robot thuc se nhan lenh.

    Tra ve list[dict]: [{'action': 'forward', 'heading': 90}, ...]
    Heading o day la heading TUYET DOI sau khi thuc hien buoc (dung de
    desktop hien thi/debug); action la lenh TUONG DOI gui cho ESP32.
    """
    if not path or len(path) < 2:
        return []

    actions = []
    heading = initial_heading
    for i in range(1, len(path)):
        prev = path[i - 1]
        curr = path[i]
        delta = (curr[0] - prev[0], curr[1] - prev[1])
        target_heading = _DELTA_TO_HEADING.get(delta)
        if target_heading is None:
            continue  # buoc khong hop le (khong lien ke), bo qua an toan

        # Trong he heading nay (0=Dong,90=Bac,180=Tay,270=Nam, tang theo
        # chieu CCW khi nhin tu tren xuong), quay CCW (+90, vd Dong->Bac)
        # la re trai; quay CW (-90, vd Dong->Nam) la re phai. Da kiem
        # chung bang vi du dia ban that.
        diff = (target_heading - heading) % 360
        if diff == 0:
            action = "forward"
        elif diff == 90:
            action = "left"
        elif diff == 270:
            action = "right"
        else:  # diff == 180
            action = "backward"

        actions.append({"action": action, "heading": target_heading})
        heading = target_heading

    return actions
