from functools import reduce


students = [
    {"name": "Alice", "age": 20, "grades": [85, 90, 88, 92]},
    {"name": "Bob", "age": 22, "grades": [78, 89, 76, 85]},
    {"name": "Charlie", "age": 21, "grades": [92, 95, 88, 94]},
    {"name": "Diana", "age": 19, "grades": [65, 72, 70, 68]},
    {"name": "Eva", "age": 23, "grades": [95, 98, 99, 97]},
    {"name": "Frank", "age": 20, "grades": [80, 84, 79, 82]},
    {"name": "Grace", "age": 22, "grades": [88, 91, 87, 90]},
    {"name": "Henry", "age": 21, "grades": [75, 80, 78, 76]},
    {"name": "Ivy", "age": 20, "grades": [93, 89, 91, 95]},
    {"name": "Jack", "age": 24, "grades": [70, 65, 68, 72]},
    {"name": "Kate", "age": 19, "grades": [82, 85, 88, 84]},
    {"name": "Leo", "age": 22, "grades": [79, 83, 81, 80]},
    {"name": "Mia", "age": 21, "grades": [96, 94, 92, 98]},
    {"name": "Noah", "age": 20, "grades": [87, 84, 90, 86]},
    {"name": "Olivia", "age": 23, "grades": [90, 92, 94, 91]},
    {"name": "Paul", "age": 19, "grades": [69, 74, 71, 70]},
    {"name": "Quinn", "age": 22, "grades": [84, 87, 89, 85]},
    {"name": "Ryan", "age": 21, "grades": [91, 93, 90, 92]},
    {"name": "Sophia", "age": 20, "grades": [77, 80, 79, 81]},
    {"name": "Thomas", "age": 24, "grades": [86, 88, 85, 87]},
    {"name": "Uma", "age": 19, "grades": [94, 96, 95, 93]},
    {"name": "Victor", "age": 22, "grades": [73, 76, 75, 74]},
    {"name": "Wendy", "age": 21, "grades": [89, 87, 90, 88]},
    {"name": "Xander", "age": 20, "grades": [83, 85, 82, 84]},
    {"name": "Zoe", "age": 23, "grades": [97, 99, 96, 98]}
]

def filter_by_age(student, target_age):
    return student["age"] == target_age


def calculate_average(grades):
    return sum(grades) / len(grades)

def add_gpa(student):
    student = student.copy()
    student["gpa"] = calculate_average(student["grades"])
    return student

def sum_gpa(total, student):
    return total + student["gpa"]

def find_max_gpa(best, current):
    return current if current["gpa"] > best["gpa"] else best


filtered_students = list(filter(lambda x: filter_by_age(x, 21), students))

students_with_gpa = list(map(add_gpa, students))

total_gpa = reduce(sum_gpa, students_with_gpa, 0)
average_gpa = total_gpa / len(students_with_gpa)

best_student = reduce(find_max_gpa, students_with_gpa)


print(f"Общий средний балл: {average_gpa:.2f}")
print(f"\nСтудент с лучшим GPA: {best_student['name']} - {best_student['gpa']}")

print(f"\nСтуденты возраста 21:")
for student in filtered_students:
    gpa = calculate_average(student["grades"])
    print(f"  {student['name']}: GPA {gpa}")

print(f"\nВсе студенты с GPA:")
for student in students_with_gpa:
    print(f"  {student['name']}: {student['gpa']}")


