import calendar
from django.urls import reverse
from .models import Event, Holiday
from datetime import date

class Calendar(calendar.HTMLCalendar):
    def __init__(self, year=None, month=None):
        self.year = year
        self.month = month
        super(Calendar, self).__init__()

    def formatday(self, day, weekday, events, holidays):
        events_per_day = events.filter(date__day=day)
        holidays_per_day = holidays.filter(date__day=day)
        
        aria_labels = [str(day)]
        d = ''
        for event in events_per_day:
            edit_url = reverse('event_edit', args=[event.id])
            d += f'<li><a href="{edit_url}" class="event-link event-{event.event_type}">{event.title}</a></li>'
            aria_labels.append(event.title)
        for holiday in holidays_per_day:
            d += f'<li class="event-holiday">{holiday.name}</li>'
            aria_labels.append(holiday.name)

        cssclass = self.cssclasses[weekday]
        if day != 0 and date.today() == date(self.year, self.month, day):
            cssclass += ' today'
            aria_labels.append("Today")
        
        aria_label_str = ", ".join(aria_labels)

        if day == 0:
            return '<td class="noday" role="gridcell">&nbsp;</td>'
        else:
            return f'<td class="{cssclass}" role="gridcell" aria-label="{aria_label_str}"><div class="day-number">{day}</div><ul>{d}</ul></td>'

    def formatweek(self, theweek, events, holidays):
        week = ''
        for d, weekday in theweek:
            week += self.formatday(d, weekday, events, holidays)
        return f'<tr role="row">{week}</tr>'

    def formatmonth(self, withyear=True, events=None, holidays=None):
        # Use empty querysets as a default if none are provided
        events = events if events is not None else Event.objects.none()
        holidays = holidays if holidays is not None else Holiday.objects.none()

        cal = f'<div class="calendar-container-django">\n'
        cal += f'<table class="calendar-table" role="grid">\n'
        cal += f'{self.formatmonthname(self.year, self.month, withyear=withyear)}\n'
        cal += f'{self.formatweekheader()}\n'
        for week in self.monthdays2calendar(self.year, self.month):
            cal += self.formatweek(week, events, holidays)
        cal += '\n</table>\n'
        cal += '</div>\n'
        return cal
