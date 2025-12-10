from functools import reduce

users = [
    {"name": "Alice", "expenses": [100, 50, 75, 200]},
    {"name": "Bob", "expenses": [50, 75, 80, 100]},
    {"name": "Charlie", "expenses": [200, 300, 50, 150]},
    {"name": "David", "expenses": [100, 200, 300, 400]},
    {"name": "Eva", "expenses": [150, 250, 350, 450]},
    {"name": "Frank", "expenses": [80, 120, 90, 110]},
    {"name": "Grace", "expenses": [300, 400, 500, 600]},
    {"name": "Henry", "expenses": [45, 65, 85, 95]},
    {"name": "Ivy", "expenses": [600, 700, 800, 900]},
    {"name": "Jack", "expenses": [25, 35, 45, 55]},
    {"name": "Kate", "expenses": [180, 220, 260, 300]},
    {"name": "Leo", "expenses": [420, 380, 460, 440]},
    {"name": "Mia", "expenses": [75, 125, 175, 225]},
    {"name": "Noah", "expenses": [950, 850, 750, 650]},
    {"name": "Olivia", "expenses": [30, 40, 50, 60]},
    {"name": "Paul", "expenses": [510, 520, 530, 540]},
    {"name": "Quinn", "expenses": [140, 160, 180, 200]},
    {"name": "Ryan", "expenses": [670, 680, 690, 700]},
    {"name": "Sophia", "expenses": [85, 95, 105, 115]},
    {"name": "Thomas", "expenses": [230, 240, 250, 260]},
    {"name": "Uma", "expenses": [720, 730, 740, 750]},
    {"name": "Victor", "expenses": [15, 25, 35, 45]},
    {"name": "Wendy", "expenses": [480, 490, 500, 510]},
    {"name": "Xander", "expenses": [330, 340, 350, 360]},
    {"name": "Zoe", "expenses": [880, 890, 900, 910]}
]

def filter_high_spenders(user):
    total_expenses = sum(user["expenses"])
    return total_expenses < 1000

def calculate_total_expenses(user):
    user = user.copy()
    user["total_expenses"] = sum(user["expenses"])
    return user

def sum_total_expenses(total, user):
    return total + user["total_expenses"]


high_spenders = list(filter(filter_high_spenders, users))

users_with_totals = list(map(calculate_total_expenses, users))


if high_spenders:
    high_spenders_with_totals = list(map(calculate_total_expenses, high_spenders))
    total_high_spenders_expenses = reduce(sum_total_expenses, high_spenders_with_totals, 0)
else:
    total_high_spenders_expenses = 0



print(f"\nПользователи с высокими расходами (>400):")
for user in high_spenders_with_totals:
    print(f"  {user['name']}: {user["total_expenses"]}")

print(f"\nОбщая сумма расходов высоких тратчиков: {total_high_spenders_expenses}")


