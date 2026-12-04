from django.db import migrations


def open_existing(apps, schema_editor):
    """Pairs that already have a confirmed or completed session get their conversation now."""
    Booking = apps.get_model("bookings", "Booking")
    Conversation = apps.get_model("chat", "Conversation")
    pairs = Booking.objects.filter(status__in=["confirmed", "completed"]).values_list("student_id", "tutor_id").distinct()
    for student_id, tutor_id in pairs:
        Conversation.objects.get_or_create(student_id=student_id, tutor_id=tutor_id)


class Migration(migrations.Migration):
    dependencies = [("chat", "0001_initial"), ("bookings", "0005_report_conversation")]
    operations = [migrations.RunPython(open_existing, migrations.RunPython.noop)]
