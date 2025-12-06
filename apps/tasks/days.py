from enum import Enum
from datetime import datetime


class WeekDays(str, Enum):
    MONDAY = "monday"
    TUESDAY = "tuesday"
    WEDNESDAY = "wednesday"
    THURSDAY = "thursday"
    FRIDAY = "friday"
    SATURDAY = "saturday"
    SUNDAY = "sunday"



WEEK_DAYS_LIST = [day.value for day in WeekDays]

def main():
    week_days = [WEEK_DAYS_LIST[0], WEEK_DAYS_LIST[1], WEEK_DAYS_LIST[2]]

    print(week_days) # ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']

    today = datetime.now().strftime("%A").lower() # e.g., 'monday'

    week_day = datetime.now().weekday()  # 0 = Monday, 6 = Sunday


    print(f"Today is {today}, which is day number {week_day} of the week.")

    





if __name__ == "__main__":
    main()

