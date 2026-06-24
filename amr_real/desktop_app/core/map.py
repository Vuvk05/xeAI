"""
core/map.py
Mo rong tu 05.zip: giu nguyen class Maps goc (__init__, randomMap dung cho
che do tranh vat can - noise ngau nhien la hop ly cho test phan ung tuc thi),
them:
  - isSolvable(start, goal): kiem tra ma tran co duong di tu start->goal
    bang BFS (dung cho che do me cung, dam bao A* luon co nghiem).
  - generateMaze(start, goal, max_retry): random map kieu randomMap() goc,
    kiem tra solvable bang BFS, random lai neu khong co loi giai. Day la
    cach "cau hinh" PDF yeu cau ("kiem tra me cung co loi giai (BFS)") ma
    khong thay doi thuat toan sinh map goc.
  - neighbors4(row, col): tra ve 4 o lan can hop le (dung chung cho BFS/A*).
"""
from random import choice
from collections import deque


class Maps(object):

    # initialize a matrix map/virtual map, prepear map data including posible positions and mark border positions
    def __init__(self, mapSize=[30, 30]):
        self.map = []
        for row in range(mapSize[0]):
            new_row = []
            for col in range(mapSize[1]):
                if (row == 0) | (row == mapSize[0] - 1) | (col == 0) | (col == mapSize[1] - 1):
                    new_node = 1
                else:
                    new_node = 0
                new_row.append(new_node)
            self.map.append(new_row)

    # create obstacts by randoming on the map
    def randomMap(self):
        if self.map is not None:
            for row in range(1, len(self.map) - 1):
                for col in range(1, len(self.map[row]) - 1):
                    obstacle = choice((0, 0, 1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 1, 0))
                    self.map[row][col] = obstacle
        else:
            print("Please initialize a map.")

    # ------------------------------------------------------------------
    # Mo rong cho che do me cung
    # ------------------------------------------------------------------
    def neighbors4(self, row, col):
        """Tra ve list (row, col) 4 o lan can hop le (trong bien map)."""
        candidates = [(row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1)]
        result = []
        for r, c in candidates:
            if 0 <= r < len(self.map) and 0 <= c < len(self.map[0]):
                result.append((r, c))
        return result

    def isSolvable(self, start, goal):
        """
        BFS kiem tra co duong di tu start (row,col) toi goal (row,col)
        tren mat phang cell == 0 (khong vat can). Tra ve True/False.
        """
        if self.map[start[0]][start[1]] != 0 or self.map[goal[0]][goal[1]] != 0:
            return False
        if start == goal:
            return True

        visited = set([start])
        queue = deque([start])
        while queue:
            current = queue.popleft()
            if current == goal:
                return True
            for nxt in self.neighbors4(*current):
                if nxt in visited:
                    continue
                if self.map[nxt[0]][nxt[1]] != 0:
                    continue
                visited.add(nxt)
                queue.append(nxt)
        return False

    def generateMaze(self, start, goal, max_retry=200):
        """
        Random map (dung lai logic randomMap() goc) lap lai toi da max_retry
        lan cho toi khi co duong di tu start->goal (kiem tra bang BFS).
        Dam bao start/goal luon la o trong (== 0) sau khi random.
        Tra ve True neu tim duoc map co loi giai, False neu het luot ma
        van khong tim duoc (hiem, map qua nho/qua nhieu vat can).
        """
        for _ in range(max_retry):
            self.randomMap()
            # dam bao start/goal khong bi chinh randomMap() bien thanh vat can
            self.map[start[0]][start[1]] = 0
            self.map[goal[0]][goal[1]] = 0
            if self.isSolvable(start, goal):
                return True
        return False
