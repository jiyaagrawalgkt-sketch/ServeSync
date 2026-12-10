"""Management command to populate realistic demo data for LNCT Smart Canteen."""
from datetime import time, timedelta
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont

from accounts.models import User
from inventory.models import Inventory
from menu.models import Category, MenuItem
from orders.models import Order, OrderItem, OrderStatusHistory, PickupSlot


CATEGORY_COLORS = {
    'Snacks & Street Food': ((249, 115, 22), (254, 215, 170)),
    'South Indian': ((16, 185, 129), (209, 250, 229)),
    'Meals & Combos': ((15, 37, 87), (219, 234, 254)),
    'Beverages': ((245, 158, 11), (254, 243, 199)),
    'Bakery & Desserts': ((236, 72, 153), (252, 231, 243)),
}


def generate_food_image(item_name, category_name, badge_text='LNCT CANTEEN'):
    """Generate a clean, attractive PNG food card placeholder image with Pillow."""
    primary_rgb, soft_rgb = CATEGORY_COLORS.get(
        category_name,
        ((30, 58, 138), (224, 231, 255)),
    )
    width, height = 640, 420
    img = Image.new('RGB', (width, height), soft_rgb)
    draw = ImageDraw.Draw(img)

    # Decorative geometric circles and accent bar
    draw.ellipse([390, -80, 720, 250], fill=primary_rgb)
    draw.ellipse([-90, 240, 210, 520], fill=primary_rgb)
    draw.rounded_rectangle([36, 36, width - 36, height - 36], radius=28, fill=(255, 255, 255))
    draw.rounded_rectangle([36, 36, width - 36, 110], radius=28, fill=primary_rgb)
    draw.rectangle([36, 82, width - 36, 110], fill=primary_rgb)

    font_lg = ImageFont.load_default(size=30)
    font_md = ImageFont.load_default(size=20)
    font_sm = ImageFont.load_default(size=16)

    draw.text((64, 58), category_name.upper(), fill=(255, 255, 255), font=font_sm)

    # Centered dish emblem circle
    cx, cy = width // 2, 225
    draw.ellipse([cx - 64, cy - 64, cx + 64, cy + 64], fill=soft_rgb, outline=primary_rgb, width=4)
    initials = ''.join(word[0] for word in item_name.split()[:2]).upper()
    draw.text((cx - 22, cy - 18), initials, fill=primary_rgb, font=font_lg)

    # Dish title
    draw.text((64, 315), item_name[:28], fill=(15, 23, 42), font=font_md)
    draw.text((64, 348), badge_text, fill=(100, 116, 139), font=font_sm)

    buffer = BytesIO()
    img.save(buffer, format='PNG')
    slug = item_name.lower().replace(' ', '_').replace('&', 'and')
    return ContentFile(buffer.getvalue(), name=f'{slug}.png')


class Command(BaseCommand):
    help = 'Populate realistic LNCT Bhopal Smart Canteen demo data.'

    @transaction.atomic
    def handle(self, *args, **options):
        self.stdout.write('Seeding LNCT Bhopal Smart Canteen demo data...')

        # 1. Demo Users
        admin_user, _ = User.objects.get_or_create(
            email='admin@lnct.ac.in',
            defaults={
                'name': 'Rajesh Verma (Canteen Admin)',
                'role': User.Role.ADMIN,
                'phone': '+91 9826011001',
                'is_staff': True,
                'is_superuser': True,
            },
        )
        admin_user.set_password('Admin@123')
        admin_user.save()

        staff_1, _ = User.objects.get_or_create(
            email='kitchen@lnct.ac.in',
            defaults={
                'name': 'Chef Ramesh Tiwari',
                'role': User.Role.STAFF,
                'phone': '+91 9826011002',
            },
        )
        staff_1.set_password('Kitchen@123')
        staff_1.save()

        staff_2, _ = User.objects.get_or_create(
            email='chef.vikram@lnct.ac.in',
            defaults={
                'name': 'Vikram Singh (Counter Staff)',
                'role': User.Role.STAFF,
                'phone': '+91 9826011003',
            },
        )
        staff_2.set_password('Kitchen@123')
        staff_2.save()

        students_spec = [
            ('aarav.student@lnct.ac.in', 'Aarav Sharma', '0103CS231001', 'CSE', '+91 9893001001'),
            ('priya.student@lnct.ac.in', 'Priya Patel', '0103IT231042', 'IT', '+91 9893001002'),
            ('rohit.student@lnct.ac.in', 'Rohit Deshmukh', '0103EC231019', 'ECE', '+91 9893001003'),
            ('ananya.student@lnct.ac.in', 'Ananya Mishra', '0103CS231055', 'CSE', '+91 9893001004'),
        ]
        students = []
        for email, name, enroll, dept, phone in students_spec:
            student, _ = User.objects.get_or_create(
                email=email,
                defaults={
                    'name': name,
                    'role': User.Role.STUDENT,
                    'enrollment_number': enroll,
                    'department': dept,
                    'phone': phone,
                },
            )
            student.set_password('Student@123')
            student.save()
            students.append(student)

        # 2. Categories
        categories_spec = [
            ('Snacks & Street Food', 'Freshly fried samosas, kachoris, sandwiches, and quick bites between lectures.'),
            ('South Indian', 'Crispy dosas, steamed idlis, and hot sambhar prepared fresh on order.'),
            ('Meals & Combos', 'Hearty campus thalis, fried rice, rajma chawal, and filling lunch combos.'),
            ('Beverages', 'Masala chai, cold coffee, fresh lime soda, and refreshing campus coolers.'),
            ('Bakery & Desserts', 'Fresh puffs, chocolate brownies, gulab jamun, and sweet treats.'),
        ]
        cat_map = {}
        for name, desc in categories_spec:
            cat, _ = Category.objects.get_or_create(name=name, defaults={'description': desc})
            cat_map[name] = cat

        # 3. Menu Items (16 items with varied prices, stock, and availability)
        items_spec = [
            ('Punjabi Samosa (2 Pcs)', 'Snacks & Street Food', '25.00', 'Crispy golden pastry stuffed with spiced potatoes & green peas, served with mint & tamarind chutney.', True, 5, 65, True),
            ('Aloo Poha & Jalebi', 'Snacks & Street Food', '35.00', 'Authentic Bhopal-style steamed poha topped with sev, onions, and 2 hot crispy jalebis.', True, 6, 40, True),
            ('Veg Grilled Sandwich', 'Snacks & Street Food', '55.00', 'Three-layer toasted sandwich loaded with spiced potato, cucumber, tomato, cheese, and mint mayo.', True, 10, 30, True),
            ('Paneer Frankie Roll', 'Snacks & Street Food', '75.00', 'Soft paratha wrap stuffed with smoky tandoori paneer cubes, onions, and tangy sauces.', True, 12, 22, True),
            ('Chole Bhature', 'Snacks & Street Food', '85.00', 'Two fluffy bhature served with spicy Amritsari chole, pickled onions, and green chillies.', True, 12, 8, True),
            ('Crispy Masala Dosa', 'South Indian', '70.00', 'Golden fermented crepe filled with spiced potato masala, served with coconut chutney & hot sambhar.', True, 12, 28, True),
            ('Steamed Idli Sambhar (3 Pcs)', 'South Indian', '45.00', 'Soft fluffy rice cakes served with aromatic vegetable sambhar and fresh coconut chutney.', True, 8, 35, True),
            ('Onion Uttapam', 'South Indian', '65.00', 'Thick savory rice pancake topped with caramelized onions, tomatoes, and fresh coriander.', True, 12, 18, True),
            ('LNCT Special Veg Thali', 'Meals & Combos', '110.00', 'Dal fry, paneer butter masala, seasonal veg, 3 butter rotis, jeera rice, salad & gulab jamun.', True, 15, 25, True),
            ('Rajma Chawal Bowl', 'Meals & Combos', '80.00', 'Slow-cooked kidney bean curry served over steamed basmati rice with kachumber salad.', True, 10, 30, True),
            ('Schezwan Veg Fried Rice', 'Meals & Combos', '75.00', 'Wok-tossed basmati rice with crunchy veggies, spring onions, and fiery schezwan sauce.', True, 12, 0, False),
            ('Adrak Masala Chai', 'Beverages', '15.00', 'Strong freshly brewed Indian tea infused with crushed ginger and cardamom.', True, 4, 120, True),
            ('Classic Cold Coffee', 'Beverages', '50.00', 'Chilled espresso blended with milk, ice cream, and drizzled with chocolate syrup.', True, 5, 45, True),
            ('Fresh Mint Nimbu Pani', 'Beverages', '25.00', 'Refreshing lemon cooler with crushed mint leaves, black salt, and chilled soda.', True, 4, 50, True),
            ('Veg Masala Patties', 'Bakery & Desserts', '25.00', 'Flaky baked puff pastry filled with spiced mixed vegetable stuffing.', True, 3, 6, True),
            ('Hot Gulab Jamun (2 Pcs)', 'Bakery & Desserts', '40.00', 'Melt-in-mouth khoya dumplings soaked in warm cardamom-rose sugar syrup.', True, 4, 0, False),
        ]

        menu_items = []
        for name, cat_name, price, desc, is_veg, prep_mins, stock_qty, is_avail in items_spec:
            item, created = MenuItem.objects.get_or_create(
                name=name,
                defaults={
                    'category': cat_map[cat_name],
                    'price': Decimal(price),
                    'description': desc,
                    'is_veg': is_veg,
                    'prep_time_minutes': prep_mins,
                    'available': is_avail,
                },
            )
            if not item.image:
                item.image.save(
                    f"{name.lower().replace(' ', '_')}.png",
                    generate_food_image(name, cat_name),
                    save=True,
                )
            inv, _ = Inventory.objects.get_or_create(menu_item=item)
            inv.quantity = stock_qty
            inv.availability_status = is_avail and stock_qty > 0
            inv.save()
            menu_items.append(item)

        # 4. Pickup Slots
        slots_spec = [
            (time(9, 0), time(9, 30), 30),
            (time(10, 30), time(11, 0), 40),
            (time(12, 0), time(12, 30), 50),
            (time(13, 0), time(13, 30), 60),
            (time(14, 0), time(14, 30), 45),
            (time(15, 30), time(16, 0), 35),
        ]
        slots = []
        for start, end, cap in slots_spec:
            slot, _ = PickupSlot.objects.get_or_create(
                start_time=start,
                end_time=end,
                defaults={'capacity': cap, 'booked_count': 0, 'is_active': True},
            )
            slots.append(slot)

        # 5. Sample Orders (only seed if no orders exist yet to keep command idempotent)
        if Order.objects.count() == 0:
            now = timezone.now()
            sample_orders_spec = [
                # Today's active kitchen orders
                (students[0], 'LNCT-2101', Order.Status.PLACED, slots[2], 0, [(menu_items[0], 2), (menu_items[11], 2)], 'Extra green chutney please.'),
                (students[1], 'LNCT-2102', Order.Status.PLACED, slots[2], 0, [(menu_items[5], 1), (menu_items[12], 1)], ''),
                (students[2], 'LNCT-2103', Order.Status.ACCEPTED, slots[3], 0, [(menu_items[8], 1), (menu_items[13], 1)], 'Less spicy.'),
                (students[3], 'LNCT-2104', Order.Status.PREPARING, slots[3], 0, [(menu_items[2], 2), (menu_items[12], 2)], ''),
                (students[0], 'LNCT-2105', Order.Status.READY, slots[1], 0, [(menu_items[1], 2), (menu_items[11], 1)], ''),
                # Today & past completed orders for rich analytics
                (students[1], 'LNCT-2090', Order.Status.COMPLETED, slots[1], 0, [(menu_items[6], 2), (menu_items[11], 2)], ''),
                (students[2], 'LNCT-2084', Order.Status.COMPLETED, slots[3], 1, [(menu_items[8], 2), (menu_items[0], 2)], ''),
                (students[3], 'LNCT-2079', Order.Status.COMPLETED, slots[2], 1, [(menu_items[5], 2), (menu_items[12], 2)], ''),
                (students[0], 'LNCT-2065', Order.Status.COMPLETED, slots[4], 2, [(menu_items[9], 1), (menu_items[13], 1)], ''),
                (students[1], 'LNCT-2058', Order.Status.COMPLETED, slots[1], 2, [(menu_items[3], 2), (menu_items[11], 2)], ''),
                (students[2], 'LNCT-2041', Order.Status.COMPLETED, slots[3], 3, [(menu_items[4], 1), (menu_items[13], 2)], ''),
                (students[3], 'LNCT-2033', Order.Status.COMPLETED, slots[2], 4, [(menu_items[8], 1), (menu_items[12], 1)], ''),
                (students[0], 'LNCT-2022', Order.Status.COMPLETED, slots[0], 5, [(menu_items[1], 3), (menu_items[11], 3)], ''),
                (students[1], 'LNCT-2015', Order.Status.CANCELLED, slots[5], 6, [(menu_items[7], 1)], 'Changed mind.'),
            ]

            for student, token, status_val, slot, days_ago, lines, note in sample_orders_spec:
                total = sum(m.price * qty for m, qty in lines)
                created_dt = now - timedelta(days=days_ago, hours=1)
                order = Order.objects.create(
                    user=student,
                    unique_token=token,
                    status=status_val,
                    pickup_slot=slot,
                    total_amount=total,
                    notes=note,
                )
                Order.objects.filter(pk=order.pk).update(created_at=created_dt)

                for m, qty in lines:
                    OrderItem.objects.create(
                        order=order,
                        menu_item=m,
                        quantity=qty,
                        price_at_purchase=m.price,
                    )

                OrderStatusHistory.objects.create(
                    order=order,
                    previous_status='',
                    new_status=Order.Status.PLACED,
                    changed_by=student,
                    note='Order placed by student.',
                )
                if status_val != Order.Status.PLACED:
                    OrderStatusHistory.objects.create(
                        order=order,
                        previous_status=Order.Status.PLACED,
                        new_status=status_val,
                        changed_by=staff_1,
                        note=f'Transitioned to {status_val}.',
                    )

                if days_ago == 0 and status_val not in (Order.Status.COMPLETED, Order.Status.CANCELLED):
                    slot.booked_count = min(slot.capacity, slot.booked_count + 1)
                    slot.save(update_fields=['booked_count'])

        self.stdout.write(self.style.SUCCESS('Demo data seeded successfully!'))
        self.stdout.write('Demo Credentials:')
        self.stdout.write('  Student : aarav.student@lnct.ac.in / Student@123')
        self.stdout.write('  Kitchen : kitchen@lnct.ac.in / Kitchen@123')
        self.stdout.write('  Admin   : admin@lnct.ac.in / Admin@123')
