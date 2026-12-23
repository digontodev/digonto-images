package dev.digonto.images

import org.junit.Assert.assertEquals
import org.junit.Test

class BoxTest {
    private fun eq(want: List<Float>, got: List<Float>) = want.zip(got).forEach { (a, b) -> assertEquals(a, b, 0.0001f) }

    @Test fun freeIsWhole() = eq(listOf(0f, 0f, 1f, 1f), Edit.box(400, 300, null))
    @Test fun squareOnWide() = eq(listOf(0.125f, 0f, 0.875f, 1f), Edit.box(400, 300, 1f))
    @Test fun wideOnSquare() = eq(listOf(0f, 0.21875f, 1f, 0.78125f), Edit.box(100, 100, 16f / 9))
    @Test fun sameShapeIsWhole() = eq(listOf(0f, 0f, 1f, 1f), Edit.box(1600, 900, 16f / 9))
    @Test fun filtersStartWithNone() = assertEquals("None", Edit.FILTERS.first())
}
